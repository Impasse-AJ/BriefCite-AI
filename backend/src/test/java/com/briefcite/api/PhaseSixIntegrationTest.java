package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.fasterxml.jackson.databind.JsonNode;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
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
@ActiveProfiles("demo")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class PhaseSixIntegrationTest {
    private static final String ORIGIN = "https://briefcite.example";
    private static final String ADMIN_EMAIL = "admin@phase-six.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final Path DOCUMENT_ROOT =
            Path.of("target/test-documents-phase-six").toAbsolutePath();

    @Container
    static final PostgreSQLContainer<?> database = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:0.8.4-pg18@sha256:"
                    + "212765b63c1462883de295c4c415edcd22191b8d8d46853e86ad05d4b577a4cb")
                    .asCompatibleSubstituteFor("postgres"));

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", database::getJdbcUrl);
        properties.add("spring.datasource.username", database::getUsername);
        properties.add("spring.datasource.password", database::getPassword);
        properties.add("JWT_SECRET", () -> JWT_SECRET);
        properties.add("INTERNAL_INGESTION_TOKEN", () -> UUID.randomUUID().toString());
        properties.add("APP_MODE", () -> "demo");
        properties.add("APP_ALLOWED_ORIGINS", () -> ORIGIN);
        properties.add("ADMIN_INITIAL_EMAIL", () -> ADMIN_EMAIL);
        properties.add("ADMIN_INITIAL_PASSWORD", () -> ADMIN_PASSWORD);
        properties.add("documents.root", DOCUMENT_ROOT::toString);
        properties.add("AI_PROVIDER", () -> "mock");
        properties.add("AI_SUMMARY_MAX_ATTEMPTS", () -> "1");
    }

    @Autowired
    TestRestTemplate http;

    @Autowired
    JdbcTemplate jdbc;

    @BeforeEach
    void resetSummaryJobs() {
        jdbc.update("DELETE FROM ai_summaries");
        jdbc.update("DELETE FROM case_actions WHERE title = 'Nueva actuación ficticia'");
        jdbc.update("DELETE FROM documents WHERE original_filename = 'fase-seis-nuevo.pdf'");
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                + "SELECT c.id, u.id FROM cases c JOIN users u ON u.email = ? "
                + "WHERE c.reference LIKE 'BC-DEMO-%' ON CONFLICT DO NOTHING", ADMIN_EMAIL);
    }

    @Test
    void migrationsMarkOnlyDemoCasesAndSummaryApiRequiresAccess() {
        List<String> versions = jdbc.queryForList(
                "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank",
                String.class);
        assertThat(versions).contains("7", "8", "9", "9003", "9004");
        assertThat(jdbc.queryForObject(
                "SELECT count(*) FROM cases WHERE reference LIKE 'BC-DEMO-%' AND is_demo",
                Long.class)).isEqualTo(6L);

        UUID realCase = createRealCase();
        assertThat(jdbc.queryForObject("SELECT is_demo FROM cases WHERE id = ?",
                Boolean.class, realCase)).isFalse();

        UUID demoCase = caseId("BC-DEMO-001");
        ResponseEntity<JsonNode> unauthenticated = exchange(
                "/api/cases/" + demoCase + "/summaries", HttpMethod.POST, null);
        assertThat(unauthenticated.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);

        String session = login();
        ResponseEntity<JsonNode> created = exchange(
                "/api/cases/" + demoCase + "/summaries", HttpMethod.POST, session);
        assertThat(created.getStatusCode()).isEqualTo(HttpStatus.ACCEPTED);
        assertThat(created.getBody().path("status").asText()).isEqualTo("PENDING");
        assertThat(created.getBody().path("provider").asText()).isEqualTo("mock");
        assertThat(created.getBody().path("requestedModel").asText()).isEqualTo("mock-v2");
        assertThat(created.getBody().path("inputFingerprint").asText())
                .matches("[0-9a-f]{64}");
        UUID summaryId = UUID.fromString(created.getBody().path("id").asText());
        assertThat(jdbc.queryForObject("SELECT max_attempts FROM ai_summaries WHERE id = ?",
                Integer.class, summaryId)).isEqualTo(1);
        assertAllowedOrigin(created);

        ResponseEntity<JsonNode> duplicate = exchange(
                "/api/cases/" + demoCase + "/summaries", HttpMethod.POST, session);
        assertThat(duplicate.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertThat(duplicate.getBody().path("code").asText())
                .isEqualTo("summary_already_running");

        ResponseEntity<JsonNode> denied = exchange(
                "/api/cases/" + realCase + "/summaries/latest", HttpMethod.GET, session);
        assertThat(denied.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
    }

    @Test
    void completedVersionsArePreservedAndFreshnessUsesCanonicalInput() {
        String session = login();
        UUID caseId = caseId("BC-DEMO-001");
        ResponseEntity<JsonNode> requested = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.POST, session);
        UUID firstId = UUID.fromString(requested.getBody().path("id").asText());

        jdbc.update("UPDATE ai_summaries SET status = 'COMPLETED', served_model = 'mock-v2', "
                + "completed_at = now(), sections_config_version = 'test-v1', "
                + "content = '{\"sections\":[]}'::jsonb, citations = '[]'::jsonb "
                + "WHERE id = ?", firstId);

        ResponseEntity<JsonNode> fresh = exchange(
                "/api/cases/" + caseId + "/summaries/latest", HttpMethod.GET, session);
        assertThat(fresh.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(fresh.getBody().path("stale").asBoolean()).isFalse();

        jdbc.update("INSERT INTO documents (case_id, original_filename, stored_filename, "
                + "mime_type, file_size, sha256, storage_path, source, status) VALUES "
                + "(?, 'fase-seis-nuevo.pdf', 'fase-seis-nuevo.pdf', 'application/pdf', "
                + "1, ?, 'originals/fase-seis-nuevo.pdf', 'API', 'RECEIVED')",
                caseId, "a".repeat(64));
        ResponseEntity<JsonNode> staleAfterDocument = exchange(
                "/api/cases/" + caseId + "/summaries/latest", HttpMethod.GET, session);
        assertThat(staleAfterDocument.getBody().path("stale").asBoolean()).isTrue();

        ResponseEntity<JsonNode> secondRequested = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.POST, session);
        UUID secondId = UUID.fromString(secondRequested.getBody().path("id").asText());
        assertThat(secondRequested.getStatusCode()).isEqualTo(HttpStatus.ACCEPTED);
        assertThat(secondRequested.getBody().path("version").asInt()).isEqualTo(2);
        jdbc.update("UPDATE ai_summaries SET status = 'COMPLETED', served_model = 'mock-v2', "
                + "completed_at = now(), sections_config_version = 'test-v1', "
                + "content = '{\"sections\":[]}'::jsonb, citations = '[]'::jsonb "
                + "WHERE id = ?", secondId);
        ResponseEntity<JsonNode> freshAfterDocumentSummary = exchange(
                "/api/cases/" + caseId + "/summaries/latest", HttpMethod.GET, session);
        assertThat(freshAfterDocumentSummary.getBody().path("stale").asBoolean()).isFalse();

        jdbc.update("INSERT INTO case_actions (case_id, title, kind, status) "
                + "VALUES (?, 'Nueva actuación ficticia', 'INTERNAL', 'OPEN')", caseId);
        ResponseEntity<JsonNode> staleAfterTracking = exchange(
                "/api/cases/" + caseId + "/summaries/latest", HttpMethod.GET, session);
        assertThat(staleAfterTracking.getBody().path("stale").asBoolean()).isTrue();

        ResponseEntity<JsonNode> regenerated = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.POST, session);
        assertThat(regenerated.getStatusCode()).isEqualTo(HttpStatus.ACCEPTED);
        assertThat(regenerated.getBody().path("version").asInt()).isEqualTo(3);

        ResponseEntity<JsonNode> history = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.GET, session);
        assertThat(history.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(history.getBody()).hasSize(3);
        assertThat(history.getBody().get(0).path("version").asInt()).isEqualTo(3);
        assertThat(history.getBody().get(2).path("id").asText()).isEqualTo(firstId.toString());
        assertThat(history.getBody().get(2).path("stale").asBoolean()).isTrue();
    }

    @Test
    void failedSummaryExposesUsageAndTechnicalMetadataWithoutPartialContent() {
        String session = login();
        UUID caseId = caseId("BC-DEMO-001");
        ResponseEntity<JsonNode> requested = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.POST, session);
        UUID summaryId = UUID.fromString(requested.getBody().path("id").asText());

        jdbc.update("UPDATE ai_summaries SET status = 'ERROR', served_model = 'claude-opus-5-5', "
                + "completed_at = now(), sections_config_version = '2026-10-13-v6', "
                + "input_tokens = 4300, output_tokens = 32000, "
                + "provider_stop_reason = 'max_tokens', provider_request_id = 'req_fictitious_usage', "
                + "error_code = 'provider_max_tokens', error_message = 'No se pudo completar el resumen' "
                + "WHERE id = ?", summaryId);

        ResponseEntity<JsonNode> latest = exchange(
                "/api/cases/" + caseId + "/summaries/latest", HttpMethod.GET, session);
        assertThat(latest.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(latest);
        JsonNode body = latest.getBody();
        assertThat(body.path("status").asText()).isEqualTo("ERROR");
        assertThat(body.path("servedModel").asText()).isEqualTo("claude-opus-5-5");
        assertThat(body.path("inputTokens").asInt()).isEqualTo(4300);
        assertThat(body.path("outputTokens").asInt()).isEqualTo(32000);
        assertThat(body.path("providerStopReason").asText()).isEqualTo("max_tokens");
        assertThat(body.path("providerRequestId").asText()).isEqualTo("req_fictitious_usage");
        assertThat(body.path("sectionsConfigVersion").asText()).isEqualTo("2026-10-13-v6");
        assertThat(body.path("content").isNull()).isTrue();
        assertThat(body.path("citations").isNull()).isTrue();

        ResponseEntity<JsonNode> history = exchange(
                "/api/cases/" + caseId + "/summaries", HttpMethod.GET, session);
        assertThat(history.getBody().get(0).path("providerRequestId").asText())
                .isEqualTo("req_fictitious_usage");
        assertThatThrownBy(() -> jdbc.update("UPDATE ai_summaries "
                + "SET content = '{\"partial\":\"Texto que nunca debe conservarse\"}'::jsonb "
                + "WHERE id = ?", summaryId)).isInstanceOf(DataIntegrityViolationException.class);
        assertThatThrownBy(() -> jdbc.update("UPDATE ai_summaries "
                + "SET citations = '[]'::jsonb WHERE id = ?", summaryId))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    private UUID createRealCase() {
        UUID clientId = jdbc.queryForObject("INSERT INTO clients "
                + "(reference, first_name, last_name) VALUES (?, 'Persona', 'Ficticia') RETURNING id",
                UUID.class, "CL-REAL-" + UUID.randomUUID());
        return jdbc.queryForObject("INSERT INTO cases "
                + "(reference, client_id, title, case_type, status) "
                + "VALUES (?, ?, 'Expediente no demo', 'BANK_FRAUD', 'ACTIVE') RETURNING id",
                UUID.class, "BC-REAL-" + UUID.randomUUID(), clientId);
    }

    private UUID caseId(String reference) {
        return jdbc.queryForObject("SELECT id FROM cases WHERE reference = ?",
                UUID.class, reference);
    }

    private String login() {
        HttpHeaders headers = originHeaders();
        ResponseEntity<JsonNode> response = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(ADMIN_EMAIL, ADMIN_PASSWORD), headers),
                JsonNode.class);
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        return response.getHeaders().getFirst(HttpHeaders.SET_COOKIE).split(";", 2)[0];
    }

    private ResponseEntity<JsonNode> exchange(String path, HttpMethod method, String cookie) {
        HttpHeaders headers = originHeaders();
        if (cookie != null) {
            headers.add(HttpHeaders.COOKIE, cookie);
        }
        return http.exchange(path, method, new HttpEntity<>(headers), JsonNode.class);
    }

    private HttpHeaders originHeaders() {
        HttpHeaders headers = new HttpHeaders();
        headers.setOrigin(ORIGIN);
        return headers;
    }

    private void assertAllowedOrigin(ResponseEntity<?> response) {
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isEqualTo(ORIGIN);
    }
}
