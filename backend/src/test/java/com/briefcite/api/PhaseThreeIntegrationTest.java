package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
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
import org.springframework.security.crypto.password.PasswordEncoder;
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
class PhaseThreeIntegrationTest {
    private static final String ORIGIN = "https://briefcite.example";
    private static final String ADMIN_EMAIL = "admin@phase-three.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final String INTERNAL_TOKEN = UUID.randomUUID().toString();

    @Container
    static final PostgreSQLContainer<?> database = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:0.8.4-pg18@sha256:212765b63c1462883de295c4c415edcd22191b8d8d46853e86ad05d4b577a4cb")
                    .asCompatibleSubstituteFor("postgres"));

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", database::getJdbcUrl);
        properties.add("spring.datasource.username", database::getUsername);
        properties.add("spring.datasource.password", database::getPassword);
        properties.add("JWT_SECRET", () -> JWT_SECRET);
        properties.add("INTERNAL_INGESTION_TOKEN", () -> INTERNAL_TOKEN);
        properties.add("APP_MODE", () -> "demo");
        properties.add("APP_ALLOWED_ORIGINS", () -> ORIGIN);
        properties.add("ADMIN_INITIAL_EMAIL", () -> ADMIN_EMAIL);
        properties.add("ADMIN_INITIAL_PASSWORD", () -> ADMIN_PASSWORD);
        properties.add("documents.root", () -> "target/test-documents-phase-three");
    }

    @Autowired
    TestRestTemplate http;

    @Autowired
    JdbcTemplate jdbc;

    @Autowired
    PasswordEncoder passwords;

    @Test
    void processingEndpointsReturnPagesBlocksAndConcatenatedText() {
        UUID documentId = insertProcessedDocument();
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);

        ResponseEntity<JsonNode> pages = exchange("/api/documents/" + documentId + "/pages",
                HttpMethod.GET, admin);
        assertThat(pages.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(pages);
        assertThat(pages.getBody()).hasSize(2);
        assertThat(pages.getBody().get(0).path("pageNumber").asInt()).isEqualTo(1);
        assertThat(pages.getBody().get(0).path("imageAreaRatio").decimalValue())
                .isEqualByComparingTo("0.25000");
        assertThat(pages.getBody().get(0).path("text").asText()).isEqualTo("Primera página");

        ResponseEntity<JsonNode> blocks = exchange(
                "/api/documents/" + documentId + "/pages/1/blocks", HttpMethod.GET, admin);
        assertThat(blocks.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(blocks);
        assertThat(blocks.getBody()).hasSize(1);
        assertThat(blocks.getBody().get(0).path("extractionMethod").asText()).isEqualTo("NATIVE");
        assertThat(blocks.getBody().get(0).path("xMin").decimalValue()).isEqualByComparingTo("10.000");

        ResponseEntity<JsonNode> text = exchange("/api/documents/" + documentId + "/text",
                HttpMethod.GET, admin);
        assertThat(text.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(text);
        assertThat(text.getBody().path("pageCount").asInt()).isEqualTo(2);
        assertThat(text.getBody().path("text").asText())
                .isEqualTo("Primera página\n\f\nSegunda página");
    }

    @Test
    void pageEndpointExposesOcrTextConfidenceAndTraceability() {
        UUID documentId = insertProcessedDocument();
        UUID pageId = jdbc.queryForObject(
                "SELECT id FROM document_pages WHERE document_id = ? AND page_number = 1",
                UUID.class, documentId);
        jdbc.update("DELETE FROM document_text_blocks WHERE page_id = ?", pageId);
        jdbc.update("UPDATE document_pages SET has_text_layer = false, requires_ocr = true, "
                        + "ocr_reason = 'NO_NATIVE_TEXT', "
                        + "text = 'Contrato de alquiler', char_count = 20, ocr_status = 'PROCESSED', "
                        + "ocr_attempts = 1, ocr_processed_at = now(), ocr_engine = 'TESSERACT', "
                        + "ocr_engine_version = '5.3.0', ocr_renderer = 'PDFIUM', "
                        + "ocr_renderer_version = '5.13.0', ocr_render_dpi = 300, "
                        + "ocr_language = 'spa', ocr_confidence = 91.25 WHERE id = ?",
                pageId);
        jdbc.update("INSERT INTO document_text_blocks (page_id, block_index, text, x_min, y_min, "
                        + "x_max, y_max, extraction_method, confidence) "
                        + "VALUES (?, 0, 'Contrato de alquiler', 36, 72, 240, 90, 'OCR', 91.25)",
                pageId);

        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        ResponseEntity<JsonNode> pages = exchange("/api/documents/" + documentId + "/pages",
                HttpMethod.GET, admin);
        assertThat(pages.getStatusCode()).isEqualTo(HttpStatus.OK);
        JsonNode page = pages.getBody().get(0);
        assertThat(page.path("text").asText()).isEqualTo("Contrato de alquiler");
        assertThat(page.path("ocrStatus").asText()).isEqualTo("PROCESSED");
        assertThat(page.path("ocrReason").asText()).isEqualTo("NO_NATIVE_TEXT");
        assertThat(page.path("ocrConfidence").decimalValue()).isEqualByComparingTo("91.25");
        assertThat(page.path("ocrEngine").asText()).isEqualTo("TESSERACT");
        assertThat(page.path("ocrEngineVersion").asText()).isEqualTo("5.3.0");
        assertThat(page.path("ocrRenderer").asText()).isEqualTo("PDFIUM");
        assertThat(page.path("ocrRenderDpi").asInt()).isEqualTo(300);
        assertThat(page.path("ocrLanguage").asText()).isEqualTo("spa");
        assertThat(page.path("ocrProcessedAt").asText()).isNotBlank();

        ResponseEntity<JsonNode> blocks = exchange(
                "/api/documents/" + documentId + "/pages/1/blocks", HttpMethod.GET, admin);
        assertThat(blocks.getBody()).hasSize(1);
        assertThat(blocks.getBody().get(0).path("extractionMethod").asText()).isEqualTo("OCR");
        assertThat(blocks.getBody().get(0).path("confidence").decimalValue())
                .isEqualByComparingTo("91.25");
    }

    @Test
    void unassignedLawyerReceivesNotFoundOnAllNewReadEndpoints() {
        UUID documentId = insertProcessedDocument();
        String email = "lawyer-" + UUID.randomUUID() + "@example.invalid";
        String password = UUID.randomUUID().toString();
        jdbc.update("INSERT INTO users (email, password_hash, name, role) "
                        + "VALUES (?, ?, 'Sin acceso', 'LAWYER')",
                email, passwords.encode(password));
        UUID caseId = jdbc.queryForObject(
                "SELECT case_id FROM documents WHERE id = ?", UUID.class, documentId);
        jdbc.update("DELETE FROM case_access WHERE case_id = ? "
                + "AND user_id = (SELECT id FROM users WHERE email = ?)", caseId, email);
        String lawyer = login(email, password);

        assertNotFound(exchange("/api/documents/" + documentId + "/pages", HttpMethod.GET, lawyer));
        assertNotFound(exchange("/api/documents/" + documentId + "/pages/1/blocks",
                HttpMethod.GET, lawyer));
        assertNotFound(exchange("/api/documents/" + documentId + "/text", HttpMethod.GET, lawyer));
    }

    @Test
    void onlyAdminCanReprocessAndProcessingDocumentReturnsConflict() {
        UUID documentId = insertProcessedDocument();
        String lawyerEmail = "lawyer-" + UUID.randomUUID() + "@example.invalid";
        String lawyerPassword = UUID.randomUUID().toString();
        UUID lawyerId = jdbc.queryForObject(
                "INSERT INTO users (email, password_hash, name, role) "
                        + "VALUES (?, ?, 'Con acceso', 'LAWYER') RETURNING id",
                UUID.class, lawyerEmail, passwords.encode(lawyerPassword));
        UUID caseId = jdbc.queryForObject("SELECT case_id FROM documents WHERE id = ?",
                UUID.class, documentId);
        jdbc.update("INSERT INTO case_access (case_id, user_id) VALUES (?, ?)", caseId, lawyerId);

        ResponseEntity<JsonNode> lawyerDenied = exchange("/api/documents/" + documentId + "/reprocess",
                HttpMethod.POST, login(lawyerEmail, lawyerPassword));
        assertThat(lawyerDenied.getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
        assertAllowedOrigin(lawyerDenied);
        assertThat(lawyerDenied.getBody().path("code").asText()).isEqualTo("admin_required");

        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        ResponseEntity<JsonNode> accepted = exchange("/api/documents/" + documentId + "/reprocess",
                HttpMethod.POST, admin);
        assertThat(accepted.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(accepted);
        assertThat(accepted.getBody().path("status").asText()).isEqualTo("RECEIVED");
        assertThat(accepted.getBody().path("pageCount").isNull()).isTrue();

        jdbc.update("UPDATE documents SET status = 'PROCESSING', processing_started_at = now() WHERE id = ?",
                documentId);
        ResponseEntity<JsonNode> conflict = exchange("/api/documents/" + documentId + "/reprocess",
                HttpMethod.POST, admin);
        assertThat(conflict.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertAllowedOrigin(conflict);
        assertThat(conflict.getBody().path("code").asText()).isEqualTo("document_processing");
    }

    private UUID insertProcessedDocument() {
        UUID clientId = UUID.randomUUID();
        UUID caseId = UUID.randomUUID();
        UUID documentId = UUID.randomUUID();
        jdbc.update("INSERT INTO clients (id, reference, first_name, last_name) "
                        + "VALUES (?, ?, 'Cliente', 'Fase tres')",
                clientId, "CL-" + UUID.randomUUID());
        jdbc.update("INSERT INTO cases (id, reference, client_id, title, case_type, status) "
                        + "VALUES (?, ?, ?, 'Procesamiento', 'BANK_FRAUD', 'ACTIVE')",
                caseId, "BC-" + UUID.randomUUID().toString().substring(0, 4).toUpperCase() + "-003", clientId);
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                        + "SELECT ?, id FROM users WHERE email = ? ON CONFLICT DO NOTHING",
                caseId, ADMIN_EMAIL);
        String sha = UUID.randomUUID().toString().replace("-", "")
                + UUID.randomUUID().toString().replace("-", "");
        jdbc.update("INSERT INTO documents (id, case_id, original_filename, stored_filename, mime_type, "
                        + "file_size, sha256, storage_path, source, status, page_count, processed_at) "
                        + "VALUES (?, ?, 'procesado.pdf', ?, 'application/pdf', 100, ?, ?, 'PORTAL', "
                        + "'PROCESSED', 2, now())",
                documentId, caseId, documentId + ".pdf", sha,
                "originals/" + caseId + "/" + documentId + ".pdf");
        UUID firstPage = jdbc.queryForObject(
                "INSERT INTO document_pages (document_id, page_number, width_pt, height_pt, char_count, "
                        + "has_text_layer, requires_ocr, image_area_ratio, text) "
                        + "VALUES (?, 1, 612, 792, 14, true, false, 0.25, 'Primera página') RETURNING id",
                UUID.class, documentId);
        jdbc.update("INSERT INTO document_pages (document_id, page_number, width_pt, height_pt, char_count, "
                        + "has_text_layer, requires_ocr, image_area_ratio, text) "
                        + "VALUES (?, 2, 612, 792, 14, true, false, 0, 'Segunda página')",
                documentId);
        jdbc.update("INSERT INTO document_text_blocks (page_id, block_index, text, x_min, y_min, "
                        + "x_max, y_max, extraction_method) "
                        + "VALUES (?, 0, 'Primera página', 10, 20, 100, 32, 'NATIVE')",
                firstPage);
        return documentId;
    }

    private ResponseEntity<JsonNode> exchange(String path, HttpMethod method, String cookie) {
        HttpHeaders headers = new HttpHeaders();
        headers.setOrigin(ORIGIN);
        headers.add(HttpHeaders.COOKIE, cookie);
        return http.exchange(path, method, new HttpEntity<>(headers), JsonNode.class);
    }

    private String login(String email, String password) {
        HttpHeaders headers = new HttpHeaders();
        headers.setOrigin(ORIGIN);
        headers.setContentType(MediaType.APPLICATION_JSON);
        ResponseEntity<JsonNode> response = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(email, password), headers), JsonNode.class);
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(response);
        return response.getHeaders().getFirst(HttpHeaders.SET_COOKIE).split(";", 2)[0];
    }

    private void assertNotFound(ResponseEntity<JsonNode> response) {
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
        assertAllowedOrigin(response);
        assertThat(response.getBody().path("code").asText()).isEqualTo("case_not_found");
    }

    private void assertAllowedOrigin(ResponseEntity<?> response) {
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isEqualTo(ORIGIN);
    }
}
