package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.unit.DataSize;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.utility.DockerImageName;

@Testcontainers
class DemoSixIntegrationTest {
    private static final String MIGRATION =
            "db/migration/demo/V9004__demo_smishing_case.sql";

    @Container
    static final PostgreSQLContainer<?> database = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:0.8.4-pg18@sha256:"
                    + "212765b63c1462883de295c4c415edcd22191b8d8d46853e86ad05d4b577a4cb")
                    .asCompatibleSubstituteFor("postgres"));

    @TempDir
    Path documentRoot;

    @Test
    void migrationsFromZeroCreateSixDemoCasesAndNoDocumentsOrSummariesForSixthCase() {
        var test = newDatabase();
        migrate(test, null);
        assertSixDemoCases(test.jdbc());

        UUID caseId = caseId(test.jdbc());
        assertThat(test.jdbc().queryForObject("SELECT status FROM cases WHERE id = ?",
                String.class, caseId)).isEqualTo("ACTIVE");
        assertThat(test.jdbc().queryForObject("SELECT case_type FROM cases WHERE id = ?",
                String.class, caseId)).isEqualTo("BANK_FRAUD");
        assertThat(test.jdbc().queryForMap("SELECT outcome_assessment, termination_type, "
                        + "outcome_reason, closed_at FROM cases WHERE id = ?", caseId).values())
                .containsOnlyNulls();
        assertThat(test.jdbc().queryForObject("SELECT description FROM cases WHERE id = ?",
                String.class, caseId)).containsIgnoringCase("público")
                .containsIgnoringCase("reconstruido").containsIgnoringCase("demostración");
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM documents WHERE case_id = ?",
                Long.class, caseId)).isZero();
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM ai_summaries WHERE case_id = ?",
                Long.class, caseId)).isZero();
        var client = test.jdbc().queryForMap("SELECT cl.first_name, cl.last_name, cl.email, cl.phone "
                + "FROM clients cl JOIN cases c ON c.client_id = cl.id WHERE c.id = ?", caseId);
        assertThat(client.get("first_name")).isEqualTo("Andrés");
        assertThat(client.get("last_name")).isEqualTo("Vilanova Soler");
        assertThat(client.get("email")).isNull();
        assertThat(client.get("phone")).isNull();

        assertThat(test.jdbc().queryForList("SELECT stage_type || ':' || status "
                        + "FROM case_stages WHERE case_id = ? ORDER BY stage_type, status",
                String.class, caseId)).contains("BANK_CUSTOMER_SERVICE:COMPLETED",
                        "FIRST_INSTANCE:IN_PROGRESS");
        assertThat(test.jdbc().queryForList("SELECT stage_type FROM case_stages "
                        + "WHERE case_id = ? AND status = 'IN_PROGRESS'", String.class, caseId))
                .containsExactly("FIRST_INSTANCE");
        assertThat(test.jdbc().queryForObject("SELECT started_at FROM case_stages "
                        + "WHERE case_id = ? AND stage_type = 'FIRST_INSTANCE'", Timestamp.class, caseId)
                .toInstant())
                .isEqualTo(Instant.parse("2023-11-21T00:00:00Z"));
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM case_deadlines "
                        + "WHERE case_id = ?", Long.class, caseId)).isZero();
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM case_actions "
                        + "WHERE case_id = ? AND status = 'OPEN' AND kind = 'INTERNAL' "
                        + "AND due_at > now() AND due_at <= now() + interval '7 days'",
                Long.class, caseId)).isEqualTo(1L);
        assertThat(test.jdbc().queryForList("SELECT version FROM flyway_schema_history "
                + "WHERE success AND version IS NOT NULL ORDER BY installed_rank", String.class))
                .containsExactly("1", "2", "3", "4", "5", "6", "7", "8", "9",
                        "9001", "9002", "9003", "9004");
    }

    @Test
    void upgradeFromV9003PreservesExistingCasesAndGrantsEnabledAdminsTheNewDemo() {
        var test = newDatabase();
        migrate(test, "9003");
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM cases WHERE is_demo",
                Long.class)).isEqualTo(5L);

        UUID admin = addUser(test.jdbc(), "ADMIN", true);
        UUID disabledAdmin = addUser(test.jdbc(), "ADMIN", false);
        test.jdbc().update("INSERT INTO case_access (case_id, user_id) "
                + "SELECT id, ? FROM cases WHERE is_demo", admin);
        UUID client = test.jdbc().queryForObject("INSERT INTO clients "
                        + "(reference, first_name, last_name) VALUES "
                        + "('CL-NON-DEMO-UPGRADE', 'Persona', 'Ficticia') RETURNING id",
                UUID.class);
        UUID realCase = test.jdbc().queryForObject("INSERT INTO cases "
                        + "(reference, client_id, title, case_type, status, description) VALUES "
                        + "('BC-TEST-006', ?, 'Asunto ajeno a la demo', 'BANK_FRAUD', 'ACTIVE', "
                        + "'El dato de prueba no debe cambiar') RETURNING id", UUID.class, client);
        List<String> casesBefore = existingCaseSnapshot(test.jdbc());
        List<String> clientsBefore = test.jdbc().queryForList(
                "SELECT row_to_json(c)::text FROM clients c ORDER BY id", String.class);

        migrate(test, null);
        assertSixDemoCases(test.jdbc());
        assertThat(existingCaseSnapshot(test.jdbc())).containsExactlyElementsOf(casesBefore);
        assertThat(test.jdbc().queryForList("SELECT row_to_json(c)::text FROM clients c "
                        + "WHERE reference <> 'CL-DEMO-006' ORDER BY id", String.class))
                .containsExactlyElementsOf(clientsBefore);
        assertThat(test.jdbc().queryForObject("SELECT is_demo FROM cases WHERE id = ?",
                Boolean.class, realCase)).isFalse();
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM case_access "
                        + "WHERE user_id = ?", Long.class, admin)).isEqualTo(6L);
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM case_access "
                        + "WHERE user_id = ?", Long.class, disabledAdmin)).isZero();
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM case_access "
                        + "WHERE user_id = ? AND case_id = ?", Long.class, admin, realCase)).isZero();

        var jwt = adminJwt(admin);
        var access = new CaseAccessService(test.jdbc());
        var read = new ReadController(test.jdbc(), access);
        assertThat(read.cases(jwt)).extracting(ReadController.CaseView::reference)
                .containsExactlyInAnyOrder("BC-DEMO-001", "BC-DEMO-002", "BC-DEMO-003",
                        "BC-DEMO-004", "BC-DEMO-005", "BC-DEMO-006");
        var tracking = new TrackingService(test.jdbc(), access,
                new CommunicationService(test.jdbc()), new StageTemplateCatalog());
        var panel = tracking.dashboard(jwt);
        var sixthAction = panel.requiresAction().stream()
                .filter(item -> "BC-DEMO-006".equals(item.caseReference())).toList();
        assertThat(sixthAction).hasSize(1);
        assertThat(sixthAction.getFirst().category()).isEqualTo("ACTION_UPCOMING");
        var sixthWait = panel.waiting().stream()
                .filter(item -> "BC-DEMO-006".equals(item.caseReference())).toList();
        assertThat(sixthWait).hasSize(1);
        assertThat(sixthWait.getFirst().waitingFor()).isEqualTo("COURT");
        assertThat(sixthWait.getFirst().expectedAt()).isNull();
        assertThat(panel.withoutNextStep()).extracting(TrackingService.CaseWithoutNextStep::caseReference)
                .doesNotContain("BC-DEMO-006");
    }

    @Test
    void emailIngestionAcceptsNewReferenceWithoutChangingTheContract() throws IOException {
        var test = newDatabase();
        migrate(test, null);
        UUID caseId = caseId(test.jdbc());
        var communications = new CommunicationService(test.jdbc());
        var storage = new DocumentStorageService(test.jdbc(), communications,
                documentRoot.toString(), DataSize.ofKilobytes(64), DataSize.ofKilobytes(65));
        storage.verifyStorage();
        var controller = new DocumentController(storage, communications,
                new CaseAccessService(test.jdbc()), test.jdbc());
        String messageId = "demo-six-ingestion@example.invalid";
        for (int attachment = 1; attachment <= 3; attachment++) {
            byte[] pdf = ("%PDF-1.7\n% Adjunto ficticio " + attachment + "\n"
                    + "1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n")
                    .getBytes(StandardCharsets.US_ASCII);
            var request = new DocumentController.EmailIngestionJson("BC-DEMO-006",
                    "prueba-ficticia-" + attachment + ".pdf",
                    Base64.getEncoder().encodeToString(pdf), "remitente@example.invalid",
                    "BC-DEMO-006", messageId, Instant.now().toString());
            var response = new TransactionTemplate(new DataSourceTransactionManager(test.dataSource()))
                    .execute(transaction -> controller.emailIngestionJson(request));
            assertThat(response).isNotNull();
            assertThat(response.getStatusCode()).isEqualTo(HttpStatus.CREATED);
            assertThat(response.getBody()).isNotNull();
            assertThat(response.getBody().caseId()).isEqualTo(caseId);
            assertThat(response.getBody().source()).isEqualTo("EMAIL");
            assertThat(Files.isRegularFile(documentRoot.resolve("originals").resolve(caseId.toString())
                    .resolve(response.getBody().id() + ".pdf"))).isTrue();
        }
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM documents WHERE case_id = ?",
                Long.class, caseId)).isEqualTo(3L);
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM communications "
                        + "WHERE case_id = ? AND provider_message_id = ?", Long.class,
                caseId, messageId)).isEqualTo(1L);
        assertThat(test.jdbc().queryForObject("SELECT count(DISTINCT communication_id) "
                + "FROM documents WHERE case_id = ?", Long.class, caseId)).isEqualTo(1L);
        assertThat(test.jdbc().queryForObject("SELECT count(*) FROM cases", Long.class)).isEqualTo(6L);
    }

    @Test
    void newDemoMigrationDoesNotRevealAnOutcome() throws IOException {
        try (var stream = getClass().getClassLoader().getResourceAsStream(MIGRATION)) {
            assertThat(stream).isNotNull();
            String sql = new String(stream.readAllBytes(), StandardCharsets.UTF_8)
                    .toLowerCase(Locale.ROOT);
            assertThat(sql).doesNotContain("sentencia", "fallo", "estima", "desestima");
        }
    }

    private record TestDatabase(String schema, String url,
            DriverManagerDataSource dataSource, JdbcTemplate jdbc) {}

    private TestDatabase newDatabase() {
        String schema = "demo_six_" + UUID.randomUUID().toString().replace("-", "");
        String separator = database.getJdbcUrl().contains("?") ? "&" : "?";
        String url = database.getJdbcUrl() + separator + "currentSchema=" + schema;
        var dataSource = new DriverManagerDataSource(url,
                database.getUsername(), database.getPassword());
        return new TestDatabase(schema, url, dataSource, new JdbcTemplate(dataSource));
    }

    private void migrate(TestDatabase test, String target) {
        var configuration = Flyway.configure().dataSource(test.url(),
                database.getUsername(), database.getPassword())
                .locations("classpath:db/migration/common", "classpath:db/migration/demo")
                .schemas(test.schema()).defaultSchema(test.schema()).outOfOrder(true);
        if (target != null) {
            configuration.target(target);
        }
        configuration.load().migrate();
    }

    private void assertSixDemoCases(JdbcTemplate jdbc) {
        assertThat(jdbc.queryForList("SELECT reference FROM cases WHERE is_demo ORDER BY reference",
                String.class)).containsExactly("BC-DEMO-001", "BC-DEMO-002", "BC-DEMO-003",
                        "BC-DEMO-004", "BC-DEMO-005", "BC-DEMO-006");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM cases "
                        + "WHERE reference LIKE 'BC-DEMO-%' AND NOT is_demo", Long.class)).isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM cases "
                        + "WHERE reference NOT LIKE 'BC-DEMO-%' AND is_demo", Long.class)).isZero();
    }

    private List<String> existingCaseSnapshot(JdbcTemplate jdbc) {
        return jdbc.queryForList("SELECT row_to_json(c)::text FROM cases c "
                + "WHERE reference <> 'BC-DEMO-006' ORDER BY id", String.class);
    }

    private UUID caseId(JdbcTemplate jdbc) {
        return jdbc.queryForObject("SELECT id FROM cases WHERE reference = 'BC-DEMO-006'",
                UUID.class);
    }

    private UUID addUser(JdbcTemplate jdbc, String role, boolean enabled) {
        return jdbc.queryForObject("INSERT INTO users (email, password_hash, name, role, enabled) "
                        + "VALUES (?, 'not-a-login-hash', 'Usuario ficticio', ?, ?) RETURNING id",
                UUID.class, UUID.randomUUID() + "@example.invalid", role, enabled);
    }

    private Jwt adminJwt(UUID userId) {
        return Jwt.withTokenValue("demo-six-integration-test")
                .header("alg", "none").subject(userId.toString()).claim("role", "ADMIN")
                .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(60)).build();
    }
}
