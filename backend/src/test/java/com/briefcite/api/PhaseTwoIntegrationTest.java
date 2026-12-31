package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.Arrays;
import java.util.Base64;
import java.util.HexFormat;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.core.io.ByteArrayResource;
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
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.utility.DockerImageName;

@Testcontainers
@ActiveProfiles("demo")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class PhaseTwoIntegrationTest {
    private static final String ORIGIN = "https://briefcite.example";
    private static final String ADMIN_EMAIL = "admin@phase-two.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final String INTERNAL_TOKEN = UUID.randomUUID().toString();
    private static final UUID DEMO_CASE = UUID.fromString("7bb9fc0b-5cbf-4da7-a638-789c24239302");
    private static final Path DOCUMENT_ROOT = Path.of("target/test-documents-phase-two").toAbsolutePath();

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
        properties.add("DOCUMENT_MAX_SIZE", () -> "256KB");
        properties.add("DOCUMENT_MAX_REQUEST_SIZE", () -> "257KB");
        properties.add("documents.root", DOCUMENT_ROOT::toString);
    }

    @Autowired
    TestRestTemplate http;

    @Autowired
    JdbcTemplate jdbc;

    @Autowired
    PasswordEncoder passwords;

    @BeforeEach
    void grantDemoCasesToTestAdmin() {
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                + "SELECT c.id, u.id FROM cases c JOIN users u ON u.email = ? "
                + "ON CONFLICT DO NOTHING", ADMIN_EMAIL);
    }

    @Test
    void uploadsValidPdfAndReturnsMetadataAndDownload() throws Exception {
        byte[] pdf = pdf("valid-upload");
        ResponseEntity<JsonNode> upload = upload(DEMO_CASE, "original-client-name.pdf", pdf, loginAdmin());

        assertThat(upload.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertAllowedOrigin(upload);
        UUID documentId = UUID.fromString(upload.getBody().path("id").asText());
        assertThat(upload.getBody().path("status").asText()).isEqualTo("RECEIVED");
        assertThat(upload.getBody().path("source").asText()).isEqualTo("PORTAL");

        var row = jdbc.queryForMap("SELECT stored_filename, storage_path, sha256 FROM documents WHERE id = ?",
                documentId);
        assertThat(row.get("stored_filename")).isEqualTo(documentId + ".pdf");
        assertThat(row.get("storage_path"))
                .isEqualTo("originals/" + DEMO_CASE + "/" + documentId + ".pdf");
        assertThat(row.get("sha256")).isEqualTo(sha256(pdf));
        Path stored = DOCUMENT_ROOT.resolve(row.get("storage_path").toString());
        assertThat(Files.readAllBytes(stored)).isEqualTo(pdf);
        assertThat(stored.getFileName().toString()).doesNotContain("original-client-name");

        ResponseEntity<JsonNode> metadata = exchange("/api/documents/" + documentId,
                HttpMethod.GET, null, loginAdmin(), JsonNode.class);
        assertThat(metadata.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(metadata.getBody().path("originalFilename").asText())
                .isEqualTo("original-client-name.pdf");
        assertThat(metadata.getBody().has("storagePath")).isFalse();

        ResponseEntity<byte[]> download = exchange("/api/documents/" + documentId + "/download",
                HttpMethod.GET, null, loginAdmin(), byte[].class);
        assertThat(download.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(download.getBody()).isEqualTo(pdf);
        assertThat(download.getHeaders().getContentType()).isEqualTo(MediaType.APPLICATION_PDF);
    }

    @Test
    void rejectsNonPdfEvenWithPdfFilename() {
        ResponseEntity<String> response = uploadError(DEMO_CASE, "disguised.pdf",
                "this is not a PDF".getBytes(StandardCharsets.UTF_8), loginAdmin());

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.UNSUPPORTED_MEDIA_TYPE);
        assertAllowedOrigin(response);
        assertThat(response.getBody()).contains("invalid_pdf");
    }

    @Test
    void rejectsFileOverConfiguredMaximum() {
        byte[] oversized = pdfOfSize(270 * 1024, "oversized");

        ResponseEntity<String> response = uploadError(DEMO_CASE, "large.pdf", oversized, loginAdmin());

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.PAYLOAD_TOO_LARGE);
        assertAllowedOrigin(response);
    }

    @Test
    void duplicateInSameCaseReturnsConflict() {
        byte[] pdf = pdf("duplicate-" + UUID.randomUUID());
        String cookie = loginAdmin();
        assertThat(upload(DEMO_CASE, "first.pdf", pdf, cookie).getStatusCode())
                .isEqualTo(HttpStatus.CREATED);

        ResponseEntity<String> duplicate = uploadError(DEMO_CASE, "second.pdf", pdf, cookie);

        assertThat(duplicate.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertAllowedOrigin(duplicate);
        assertThat(duplicate.getBody()).contains("duplicate_document");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM documents WHERE case_id = ? AND sha256 = ?",
                Long.class, DEMO_CASE, sha256(pdf))).isEqualTo(1L);
    }

    @Test
    void uploadWithoutAuthenticationReturnsUnauthorized() {
        ResponseEntity<String> response = uploadError(DEMO_CASE, "unauthenticated.pdf",
                pdf("unauthenticated"), null);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
        assertAllowedOrigin(response);
    }

    @Test
    void lawyerCannotDownloadDocumentFromUnassignedCase() {
        UUID clientId = UUID.randomUUID();
        UUID otherCase = UUID.randomUUID();
        UUID lawyerId = UUID.randomUUID();
        String lawyerEmail = "lawyer-" + UUID.randomUUID() + "@example.invalid";
        String lawyerPassword = UUID.randomUUID().toString();
        jdbc.update("INSERT INTO clients (id, reference, first_name, last_name) VALUES (?, ?, 'Ana', 'Letrada')",
                clientId, "CL-" + UUID.randomUUID());
        jdbc.update("INSERT INTO cases (id, reference, client_id, title, case_type, status) "
                        + "VALUES (?, ?, ?, 'Segundo expediente', 'BANK_FRAUD', 'ACTIVE')",
                otherCase, caseReference(), clientId);
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                        + "SELECT ?, id FROM users WHERE email = ? ON CONFLICT DO NOTHING",
                otherCase, ADMIN_EMAIL);
        jdbc.update("INSERT INTO users (id, email, password_hash, name, role) "
                        + "VALUES (?, ?, ?, 'Abogada', 'LAWYER')",
                lawyerId, lawyerEmail, passwords.encode(lawyerPassword));
        jdbc.update("DELETE FROM case_access WHERE case_id = ? AND user_id = ?", otherCase, lawyerId);

        ResponseEntity<JsonNode> uploaded = upload(otherCase, "other-case.pdf",
                pdf("other-case-" + UUID.randomUUID()), loginAdmin());
        UUID documentId = UUID.fromString(uploaded.getBody().path("id").asText());
        String lawyerCookie = login(lawyerEmail, lawyerPassword);

        ResponseEntity<String> denied = exchange("/api/documents/" + documentId + "/download",
                HttpMethod.GET, null, lawyerCookie, String.class);

        assertThat(denied.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
        assertAllowedOrigin(denied);
        assertThat(denied.getBody()).contains("case_not_found");
    }

    @Test
    void internalEmailIngestionAcceptsOwnToken() {
        MultiValueMap<String, Object> body = emailBody("BC-DEMO-001",
                "email.pdf", pdf("email-" + UUID.randomUUID()));
        HttpHeaders headers = multipartHeaders(null);
        headers.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);

        ResponseEntity<JsonNode> response = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(body, headers), JsonNode.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertAllowedOrigin(response);
        assertThat(response.getBody().path("source").asText()).isEqualTo("EMAIL");
        assertThat(response.getBody().path("emailSender").asText()).isEqualTo("sender@example.invalid");
        assertThat(response.getBody().path("emailMessageId").asText()).startsWith("message-");
    }

    @Test
    void internalEmailIngestionAcceptsJsonWithBase64Pdf() {
        byte[] pdf = pdfOfSize(176125, "json-email-" + UUID.randomUUID());
        var request = new DocumentController.EmailIngestionJson(
                "BC-DEMO-001", "correo-json.pdf", Base64.getEncoder().encodeToString(pdf),
                "sender@example.invalid", "Documento por JSON",
                "message-" + UUID.randomUUID() + "@example.invalid", Instant.now().toString());
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);

        ResponseEntity<JsonNode> response = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(request, headers), JsonNode.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertAllowedOrigin(response);
        assertThat(response.getBody().path("originalFilename").asText()).isEqualTo("correo-json.pdf");
        assertThat(response.getBody().path("fileSize").asLong()).isEqualTo(pdf.length);
        assertThat(response.getBody().path("source").asText()).isEqualTo("EMAIL");
        UUID documentId = UUID.fromString(response.getBody().path("id").asText());
        assertThat(jdbc.queryForObject("SELECT sha256 FROM documents WHERE id = ?", String.class, documentId))
                .isEqualTo(sha256(pdf));
    }

    @Test
    void internalEmailIngestionRejectsInvalidBase64() {
        var request = new DocumentController.EmailIngestionJson(
                "BC-DEMO-001", "base64-invalido.pdf", "not-base64!!!",
                "sender@example.invalid", "Documento inválido",
                "message-" + UUID.randomUUID() + "@example.invalid", Instant.now().toString());
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);

        ResponseEntity<String> response = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(request, headers), String.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertAllowedOrigin(response);
        assertThat(response.getBody()).contains("invalid_base64");
    }

    @Test
    void internalEmailIngestionRejectsMissingTokenAndSessionCookie() {
        ResponseEntity<String> missing = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(emailBody("BC-DEMO-001", "missing-token.pdf", pdf("missing-token")),
                        multipartHeaders(null)), String.class);
        assertThat(missing.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
        assertAllowedOrigin(missing);

        HttpHeaders cookieHeaders = multipartHeaders(loginAdmin());
        cookieHeaders.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);
        ResponseEntity<String> cookieRejected = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(emailBody("BC-DEMO-001", "cookie.pdf", pdf("cookie")), cookieHeaders),
                String.class);

        assertThat(cookieRejected.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
        assertAllowedOrigin(cookieRejected);
        assertThat(cookieRejected.getBody()).contains("internal_auth_required");
    }

    @Test
    void internalEmailIngestionDoesNotCreateUnknownCase() {
        long casesBefore = jdbc.queryForObject("SELECT count(*) FROM cases", Long.class);
        HttpHeaders headers = multipartHeaders(null);
        headers.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);

        ResponseEntity<String> response = http.exchange("/api/internal/email-ingestion", HttpMethod.POST,
                new HttpEntity<>(emailBody("BC-NONE-999", "unknown.pdf", pdf("unknown")), headers),
                String.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
        assertAllowedOrigin(response);
        assertThat(response.getBody()).contains("case_not_found", "no se ha creado ninguno");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM cases", Long.class)).isEqualTo(casesBefore);
    }

    private ResponseEntity<JsonNode> upload(UUID caseId, String filename, byte[] content, String cookie) {
        return http.exchange("/api/cases/" + caseId + "/documents", HttpMethod.POST,
                new HttpEntity<>(fileBody(filename, content), multipartHeaders(cookie)), JsonNode.class);
    }

    private ResponseEntity<String> uploadError(UUID caseId, String filename, byte[] content, String cookie) {
        return http.exchange("/api/cases/" + caseId + "/documents", HttpMethod.POST,
                new HttpEntity<>(fileBody(filename, content), multipartHeaders(cookie)), String.class);
    }

    private <T> ResponseEntity<T> exchange(String path, HttpMethod method, Object body, String cookie,
            Class<T> responseType) {
        HttpHeaders headers = originHeaders();
        if (cookie != null) {
            headers.add(HttpHeaders.COOKIE, cookie);
        }
        return http.exchange(path, method, new HttpEntity<>(body, headers), responseType);
    }

    private String loginAdmin() {
        return login(ADMIN_EMAIL, ADMIN_PASSWORD);
    }

    private String login(String email, String password) {
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        ResponseEntity<JsonNode> response = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(email, password), headers), JsonNode.class);
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(response);
        return response.getHeaders().getFirst(HttpHeaders.SET_COOKIE).split(";", 2)[0];
    }

    private HttpHeaders originHeaders() {
        HttpHeaders headers = new HttpHeaders();
        headers.setOrigin(ORIGIN);
        return headers;
    }

    private HttpHeaders multipartHeaders(String cookie) {
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.MULTIPART_FORM_DATA);
        if (cookie != null) {
            headers.add(HttpHeaders.COOKIE, cookie);
        }
        return headers;
    }

    private MultiValueMap<String, Object> fileBody(String filename, byte[] content) {
        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("file", namedResource(filename, content));
        return body;
    }

    private MultiValueMap<String, Object> emailBody(String reference, String filename, byte[] content) {
        MultiValueMap<String, Object> body = fileBody(filename, content);
        body.add("caseReference", reference);
        body.add("sender", "sender@example.invalid");
        body.add("subject", "Documento recibido");
        body.add("messageId", "message-" + UUID.randomUUID() + "@example.invalid");
        body.add("receivedAt", Instant.now().toString());
        return body;
    }

    private ByteArrayResource namedResource(String filename, byte[] content) {
        return new ByteArrayResource(content) {
            @Override
            public String getFilename() {
                return filename;
            }
        };
    }

    private byte[] pdf(String marker) {
        return ("%PDF-1.7\n% BriefCite test " + marker
                + "\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n")
                .getBytes(StandardCharsets.US_ASCII);
    }

    private byte[] pdfOfSize(int size, String marker) {
        byte[] content = new byte[size];
        Arrays.fill(content, (byte) ' ');
        byte[] header = ("%PDF-1.7\n% BriefCite test " + marker + "\n")
                .getBytes(StandardCharsets.US_ASCII);
        byte[] eof = "\n%%EOF\n".getBytes(StandardCharsets.US_ASCII);
        System.arraycopy(header, 0, content, 0, header.length);
        System.arraycopy(eof, 0, content, content.length - eof.length, eof.length);
        return content;
    }

    private String sha256(byte[] content) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(content));
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }

    private String caseReference() {
        String value = UUID.randomUUID().toString().replace("-", "").substring(0, 4).toUpperCase();
        return "BC-" + value + "-" + String.format("%03d", Math.abs(value.hashCode()) % 1000);
    }

    private void assertAllowedOrigin(ResponseEntity<?> response) {
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isEqualTo(ORIGIN);
    }
}
