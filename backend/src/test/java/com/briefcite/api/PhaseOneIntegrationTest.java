package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import org.flywaydb.core.Flyway;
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
class PhaseOneIntegrationTest {
    private static final String ADMIN_EMAIL = "admin@integration.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final String INTERNAL_TOKEN = UUID.randomUUID().toString();
    private static final String PRODUCTION_ORIGIN = "https://briefcite.example";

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
        properties.add("documents.root", () -> "target/test-documents-phase-one");
        properties.add("APP_MODE", () -> "demo");
        properties.add("ADMIN_INITIAL_EMAIL", () -> ADMIN_EMAIL);
        properties.add("ADMIN_INITIAL_PASSWORD", () -> ADMIN_PASSWORD);
        properties.add("APP_ALLOWED_ORIGINS", () -> PRODUCTION_ORIGIN + ", http://localhost:8110");
    }

    @Autowired
    JdbcTemplate jdbc;

    @Autowired
    Flyway flyway;

    @Autowired
    TestRestTemplate http;

    @Test
    void migrationsApplyToFreshPostgres() {
        assertThat(flyway.getConfiguration().isOutOfOrder()).isTrue();
        List<String> versions = jdbc.queryForList(
                "SELECT version FROM flyway_schema_history WHERE success = true ORDER BY installed_rank",
                String.class);
        assertThat(versions).containsExactly("1", "2", "3", "4", "5", "6", "7", "8", "9", "9001", "9002", "9003", "9004");
        List<String> tables = jdbc.queryForList(
                "SELECT table_name FROM information_schema.tables "
                        + "WHERE table_schema = 'public' AND table_name IN "
                        + "('users','clients','cases','documents','document_pages','document_text_blocks',"
                        + "'communications','case_stages','case_actions','case_deadlines','case_waits',"
                        + "'response_registrations','response_registration_communications') "
                        + "ORDER BY table_name", String.class);
        assertThat(tables).containsExactly("case_actions", "case_deadlines", "case_stages",
                "case_waits", "cases", "clients", "communications", "document_pages",
                "document_text_blocks", "documents", "response_registration_communications",
                "response_registrations", "users");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_extension WHERE extname = 'vector'", Long.class))
                .isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM users", Long.class)).isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT password_hash FROM users", String.class))
                .startsWith("$2");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access", Long.class))
                .as("the first administrator can open every demo case").isEqualTo(6L);
    }

    @Test
    void healthIsPublicAndCasesRequireLogin() {
        assertThat(http.getForEntity("/api/health", JsonNode.class).getStatusCode()).isEqualTo(HttpStatus.OK);
        HttpHeaders invalidAuthorization = new HttpHeaders();
        invalidAuthorization.setBearerAuth("invalid");
        assertThat(http.exchange("/api/health", HttpMethod.GET,
                new HttpEntity<>(invalidAuthorization), JsonNode.class).getStatusCode())
                .isEqualTo(HttpStatus.OK);
        assertThat(http.getForEntity("/api/cases", JsonNode.class).getStatusCode())
                .isEqualTo(HttpStatus.UNAUTHORIZED);

        HttpHeaders loginHeaders = new HttpHeaders();
        loginHeaders.setContentType(MediaType.APPLICATION_JSON);
        var login = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(ADMIN_EMAIL, ADMIN_PASSWORD), loginHeaders),
                JsonNode.class);
        assertThat(login.getStatusCode()).isEqualTo(HttpStatus.OK);
        String setCookie = login.getHeaders().getFirst(HttpHeaders.SET_COOKIE);
        assertThat(setCookie).contains("HttpOnly", "SameSite=Strict");
        String cookie = setCookie.split(";", 2)[0];

        HttpHeaders authenticated = new HttpHeaders();
        authenticated.add(HttpHeaders.COOKIE, cookie);
        var cases = http.exchange("/api/cases", HttpMethod.GET,
                new HttpEntity<>(authenticated), JsonNode.class);
        assertThat(cases.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(cases.getBody()).isNotNull();
        assertThat(cases.getBody().isArray()).isTrue();
        assertThat(cases.getBody().findValuesAsText("reference")).contains("BC-DEMO-001");

        assertThat(http.exchange("/api/cases/00000000-0000-0000-0000-000000000000",
                HttpMethod.GET, new HttpEntity<>(authenticated), JsonNode.class).getStatusCode())
                .isEqualTo(HttpStatus.NOT_FOUND);

        var me = http.exchange("/api/auth/me", HttpMethod.GET,
                new HttpEntity<>(authenticated), JsonNode.class);
        assertThat(me.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(me.getBody().path("appMode").asText()).isEqualTo("demo");
    }

    @Test
    void demoCaseHasFictitiousClientAndNoDocuments() {
        assertThat(jdbc.queryForObject(
                "SELECT c.first_name || ' ' || c.last_name FROM clients c "
                        + "JOIN cases x ON x.client_id = c.id WHERE x.reference = ?",
                String.class, "BC-DEMO-001")).isEqualTo("Carlos Martínez");
        assertThat(jdbc.queryForObject("SELECT case_type FROM cases WHERE reference = ?",
                String.class, "BC-DEMO-001")).isEqualTo("BANK_FRAUD");
        assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE reference = ?",
                String.class, "BC-DEMO-001")).isEqualTo("ACTIVE");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM documents", Long.class)).isZero();
    }

    @Test
    void loginAllowsConfiguredBrowserOrigin() {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.setOrigin(PRODUCTION_ORIGIN);

        var response = http.exchange("/api/auth/login", HttpMethod.POST,
                new HttpEntity<>(new AuthController.LoginRequest(ADMIN_EMAIL, ADMIN_PASSWORD), headers),
                JsonNode.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isEqualTo(PRODUCTION_ORIGIN);
    }

    @Test
    void loginRejectsUnconfiguredBrowserOrigin() {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.setOrigin("https://not-allowed.example.invalid");

        var response = http.exchange("/api/auth/login", HttpMethod.POST,
                new HttpEntity<>(new AuthController.LoginRequest(ADMIN_EMAIL, ADMIN_PASSWORD), headers),
                String.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.FORBIDDEN);
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isNull();
    }
}
