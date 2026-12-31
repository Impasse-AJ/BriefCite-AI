package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.security.oauth2.jwt.Jwt;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.utility.DockerImageName;

@Testcontainers
class MigrationUpgradeIntegrationTest {
    @Container
    static final PostgreSQLContainer<?> database = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:0.8.4-pg18@sha256:212765b63c1462883de295c4c415edcd22191b8d8d46853e86ad05d4b577a4cb")
                    .asCompatibleSubstituteFor("postgres"));

    @Test
    void providerMetadataMigrationPreservesCompletedAndFailedProductionVersions() {
        String schema = "usage_upgrade_" + UUID.randomUUID().toString().replace("-", "");
        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .schemas(schema).defaultSchema(schema)
                .locations("classpath:db/migration/common").target("8").load().migrate();
        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .schemas(schema).defaultSchema(schema)
                .locations("classpath:db/migration/demo").ignoreMigrationPatterns("*:missing")
                .target("9004").load().migrate();
        String separator = database.getJdbcUrl().contains("?") ? "&" : "?";
        var dataSource = new DriverManagerDataSource(database.getJdbcUrl()
                + separator + "currentSchema=" + schema, database.getUsername(), database.getPassword());
        JdbcTemplate jdbc = new JdbcTemplate(dataSource);
        UUID admin = jdbc.queryForObject("INSERT INTO users (email, password_hash, name, role) "
                + "VALUES ('usage-upgrade@example.invalid', 'hash', 'Admin', 'ADMIN') RETURNING id",
                UUID.class);
        UUID caseId = jdbc.queryForObject("SELECT id FROM cases WHERE reference = 'BC-DEMO-006'",
                UUID.class);
        jdbc.update("INSERT INTO ai_summaries (case_id, version, status, provider, requested_model, "
                + "served_model, requested_by, input_fingerprint, sections_config_version, "
                + "content, citations, completed_at, input_tokens, output_tokens) VALUES "
                + "(?, 1, 'COMPLETED', 'mock', 'mock-v2', 'mock-v2', ?, ?, '2026-10-13-v6', "
                + "'{\"sections\":[]}'::jsonb, '[]'::jsonb, now(), 0, 0)",
                caseId, admin, "a".repeat(64));
        jdbc.update("INSERT INTO ai_summaries (case_id, version, status, provider, requested_model, "
                + "requested_by, input_fingerprint, attempts, max_attempts, error_code, error_message) "
                + "VALUES (?, 2, 'ERROR', 'anthropic', 'claude-opus-5-5', ?, ?, 1, 1, "
                + "'provider_max_tokens', 'No se pudo completar el resumen')",
                caseId, admin, "b".repeat(64));
        List<String> before = jdbc.queryForList(
                "SELECT to_jsonb(s)::text FROM ai_summaries s ORDER BY version", String.class);

        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .schemas(schema).defaultSchema(schema)
                .locations("classpath:db/migration/common", "classpath:db/migration/demo")
                .outOfOrder(true).load().migrate();

        assertThat(jdbc.queryForList("SELECT (to_jsonb(s) - 'provider_stop_reason' "
                + "- 'provider_request_id')::text FROM ai_summaries s ORDER BY version", String.class))
                .containsExactlyElementsOf(before);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM ai_summaries "
                + "WHERE provider_stop_reason IS NULL AND provider_request_id IS NULL", Long.class))
                .isEqualTo(2L);
        assertThat(jdbc.queryForObject("SELECT success FROM flyway_schema_history WHERE version = '9'",
                Boolean.class)).isTrue();
    }

    @Test
    void commonMigrationsApplyAfterDemoV9001OnExistingDemoDatabase() {
        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .locations("classpath:db/migration/common").target("1").load().migrate();
        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .locations("classpath:db/migration/demo").ignoreMigrationPatterns("*:missing")
                .target("9001").load().migrate();

        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .locations("classpath:db/migration/common", "classpath:db/migration/demo")
                .outOfOrder(true).target("5").load().migrate();

        var dataSource = new DriverManagerDataSource(
                database.getJdbcUrl(), database.getUsername(), database.getPassword());
        JdbcTemplate jdbc = new JdbcTemplate(dataSource);
        jdbc.update("INSERT INTO users (email, password_hash, name, role, enabled) VALUES "
                + "('admin-upgrade@example.invalid', 'hash', 'Admin', 'ADMIN', true)");
        UUID adminId = jdbc.queryForObject(
                "SELECT id FROM users WHERE email = 'admin-upgrade@example.invalid'", UUID.class);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access WHERE user_id = ?",
                Long.class, adminId)).isZero();

        Flyway.configure().dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
                .locations("classpath:db/migration/common", "classpath:db/migration/demo")
                .outOfOrder(true).load().migrate();

        List<String> installed = jdbc.queryForList(
                "SELECT version FROM flyway_schema_history WHERE success = true ORDER BY installed_rank",
                String.class);
        assertThat(installed).containsExactly("1", "9001", "2", "3", "4", "5", "6", "7", "8", "9", "9002", "9003", "9004");
        assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE reference = 'BC-DEMO-001'",
                String.class)).isEqualTo("ACTIVE");
        assertThat(jdbc.queryForObject(
                "SELECT count(*) FROM cases WHERE reference LIKE 'BC-DEMO-%' AND is_demo",
                Long.class)).isEqualTo(6L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access WHERE user_id = ?",
                Long.class, adminId)).isEqualTo(6L);
        assertThat(jdbc.queryForList("SELECT c.reference FROM cases c "
                        + "JOIN case_access a ON a.case_id = c.id "
                        + "WHERE a.user_id = ? ORDER BY c.reference", String.class, adminId))
                .containsExactly("BC-DEMO-001", "BC-DEMO-002", "BC-DEMO-003",
                        "BC-DEMO-004", "BC-DEMO-005", "BC-DEMO-006");

        Jwt admin = Jwt.withTokenValue("upgrade-test")
                .header("alg", "none")
                .subject(adminId.toString())
                .claim("role", "ADMIN")
                .issuedAt(Instant.now())
                .expiresAt(Instant.now().plusSeconds(60))
                .build();
        var access = new CaseAccessService(jdbc);
        var cases = new ReadController(jdbc, access).cases(admin);
        assertThat(cases).hasSize(6);
        assertThat(cases).extracting(ReadController.CaseView::reference)
                .containsExactlyInAnyOrder("BC-DEMO-001", "BC-DEMO-002", "BC-DEMO-003",
                        "BC-DEMO-004", "BC-DEMO-005", "BC-DEMO-006");
        var dashboard = new TrackingService(jdbc, access, new CommunicationService(jdbc),
                new StageTemplateCatalog()).dashboard(admin);
        assertThat(dashboard.requiresAction()).isNotEmpty();
        assertThat(dashboard.waiting()).isNotEmpty();
        assertThat(dashboard.withoutNextStep()).isNotEmpty();

        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_users_grant_case_access'", Long.class)).isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_cases_grant_access'", Long.class)).isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_cases_normalize_legacy_demo_status'", Long.class)).isZero();

        jdbc.update("INSERT INTO users (email, password_hash, name, role, enabled) VALUES "
                + "('new-lawyer@example.invalid', 'hash', 'New lawyer', 'LAWYER', true)");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access a JOIN users u "
                        + "ON u.id = a.user_id WHERE u.email = 'new-lawyer@example.invalid'",
                Long.class)).isZero();
        jdbc.update("INSERT INTO clients (reference, first_name, last_name) "
                + "VALUES ('CL-UPGRADE-NEW', 'Persona', 'Ficticia')");
        jdbc.update("INSERT INTO cases (reference, client_id, title, case_type, status) "
                + "VALUES ('BC-UPGRADE-NEW', (SELECT id FROM clients WHERE reference = "
                + "'CL-UPGRADE-NEW'), 'Expediente nuevo', 'BANK_FRAUD', 'ACTIVE')");
        assertThat(jdbc.queryForList("SELECT u.email FROM case_access a JOIN users u ON u.id = a.user_id "
                        + "WHERE a.case_id = (SELECT id FROM cases WHERE reference = 'BC-UPGRADE-NEW') "
                        + "ORDER BY u.email", String.class))
                .containsExactly("new-lawyer@example.invalid");
    }
}
