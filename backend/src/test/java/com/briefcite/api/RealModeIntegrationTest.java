package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.utility.DockerImageName;

@Testcontainers
@ActiveProfiles("real")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class RealModeIntegrationTest {
    private static final String ADMIN_EMAIL = "admin@real-test.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final String INTERNAL_TOKEN = UUID.randomUUID().toString();

    @Container
    static final PostgreSQLContainer<?> database = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:0.8.4-pg18@sha256:212765b63c1462883de295c4c415edcd22191b8d8d46853e86ad05d4b577a4cb")
                    .asCompatibleSubstituteFor("postgres"));

    @DynamicPropertySource
    static void databaseProperties(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", database::getJdbcUrl);
        properties.add("spring.datasource.username", database::getUsername);
        properties.add("spring.datasource.password", database::getPassword);
        properties.add("JWT_SECRET", () -> JWT_SECRET);
        properties.add("INTERNAL_INGESTION_TOKEN", () -> INTERNAL_TOKEN);
        properties.add("documents.root", () -> "target/test-documents-real-mode");
        properties.add("APP_MODE", () -> "real");
        properties.add("ADMIN_INITIAL_EMAIL", () -> ADMIN_EMAIL);
        properties.add("ADMIN_INITIAL_PASSWORD", () -> ADMIN_PASSWORD);
    }

    @Autowired
    JdbcTemplate jdbc;

    @Autowired
    TestRestTemplate http;

    @Test
    void realModeAppliesOnlyCommonMigrationsAndAdminHasNoImplicitAccess() {
        List<String> versions = jdbc.queryForList(
                "SELECT version FROM flyway_schema_history WHERE success = true ORDER BY installed_rank",
                String.class);
        assertThat(versions).containsExactly("1", "2", "3", "4", "5", "6", "7", "8", "9");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM cases", Long.class)).isZero();
        assertThat(jdbc.queryForObject(
                "SELECT count(*) FROM cases WHERE is_demo", Long.class)).isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_users_grant_case_access'", Long.class)).isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_cases_grant_access'", Long.class)).isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname = "
                + "'trg_cases_normalize_legacy_demo_status'", Long.class)).isEqualTo(1L);

        UUID clientId = jdbc.queryForObject("INSERT INTO clients "
                + "(reference, first_name, last_name) VALUES "
                + "('CL-REAL-TEST', 'Persona', 'Ficticia') RETURNING id", UUID.class);
        UUID caseId = jdbc.queryForObject("INSERT INTO cases "
                + "(reference, client_id, title, case_type, status) VALUES "
                + "('BC-REAL-TEST', ?, 'Expediente sin concesión', 'BANK_FRAUD', 'ACTIVE') "
                + "RETURNING id", UUID.class, clientId);
        UUID adminId = jdbc.queryForObject("SELECT id FROM users WHERE email = ?",
                UUID.class, ADMIN_EMAIL);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access WHERE user_id = ?",
                Long.class, adminId)).isZero();

        HttpHeaders loginHeaders = new HttpHeaders();
        loginHeaders.setContentType(MediaType.APPLICATION_JSON);
        ResponseEntity<JsonNode> login = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(ADMIN_EMAIL, ADMIN_PASSWORD),
                        loginHeaders), JsonNode.class);
        assertThat(login.getStatusCode()).isEqualTo(HttpStatus.OK);
        String setCookie = login.getHeaders().getFirst(HttpHeaders.SET_COOKIE);
        assertThat(setCookie).isNotNull();
        String sessionCookie = setCookie.split(";", 2)[0];
        HttpHeaders authenticated = new HttpHeaders();
        authenticated.add(HttpHeaders.COOKIE, sessionCookie);
        ResponseEntity<JsonNode> denied = http.exchange("/api/cases/" + caseId,
                HttpMethod.GET, new HttpEntity<>(authenticated), JsonNode.class);
        assertThat(denied.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
        assertThat(denied.getBody()).isNotNull();
        assertThat(denied.getBody().path("code").asText()).isEqualTo("case_not_found");
    }
}
