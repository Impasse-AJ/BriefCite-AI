package com.briefcite.api;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.fasterxml.jackson.databind.JsonNode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Base64;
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
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.jwt.Jwt;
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
class PhaseFiveIntegrationTest {
    private static final String ORIGIN = "https://briefcite.example";
    private static final String ADMIN_EMAIL = "admin@phase-five.example.invalid";
    private static final String ADMIN_PASSWORD = UUID.randomUUID().toString();
    private static final String JWT_SECRET = UUID.randomUUID().toString() + UUID.randomUUID();
    private static final String INTERNAL_TOKEN = UUID.randomUUID().toString();
    private static final Path DOCUMENT_ROOT =
            Path.of("target/test-documents-phase-five").toAbsolutePath();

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

    @Autowired
    TrackingService tracking;

    @BeforeEach
    void grantDemoCasesToTestAdmin() {
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                + "SELECT c.id, u.id FROM cases c JOIN users u ON u.email = ? "
                + "ON CONFLICT DO NOTHING", ADMIN_EMAIL);
    }

    @Test
    void stageTemplatesAndDatabaseInvariantsAreEnforced() {
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        ResponseEntity<JsonNode> templates = exchange("/api/tracking/stage-templates",
                HttpMethod.GET, null, admin);
        assertThat(templates.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(templates);
        assertThat(templates.getBody()).hasSize(11);
        assertThat(templates.getBody().findValuesAsText("type")).contains(
                "BANK_CUSTOMER_SERVICE", "BANK_OF_SPAIN", "BROKER_PLATFORM_CLAIM",
                "NEGOTIATION", "CONTENT_PLATFORM", "AEPD", "CRIMINAL_PROCEEDINGS",
                "FIRST_INSTANCE", "APPEAL", "CASSATION", "ENFORCEMENT");
        assertThat(templates.getBody().findValuesAsText("label"))
                .allMatch(label -> !label.isBlank());

        Long derivedColumns = jdbc.queryForObject("SELECT count(*) FROM information_schema.columns "
                        + "WHERE table_schema = 'public' AND column_name IN "
                        + "('turn', 'case_turn', 'overdue', 'is_overdue')",
                Long.class);
        assertThat(derivedColumns).isZero();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_trigger WHERE tgname IN "
                        + "('trg_users_grant_case_access', 'trg_cases_normalize_legacy_demo_status')",
                Long.class)).isZero();

        UUID caseId = createCase("Invariantes");
        assertThatThrownBy(() -> jdbc.update("INSERT INTO case_stages "
                        + "(case_id, stage_type, route, step, authority, status, started_at) "
                        + "VALUES (?, 'AEPD', 'ADMINISTRATIVE', 'DATA_PROTECTION_PROCEEDING', "
                        + "'AEPD', 'SUSPENDED', now())", caseId))
                .isInstanceOf(DataIntegrityViolationException.class);
        assertThatThrownBy(() -> jdbc.update(
                        "UPDATE cases SET status = 'CLOSED' WHERE id = ?", caseId))
                .isInstanceOf(DataIntegrityViolationException.class);

        UUID adminId = jdbc.queryForObject("SELECT id FROM users WHERE email = ?", UUID.class,
                ADMIN_EMAIL);
        assertThatThrownBy(() -> jdbc.update("UPDATE cases SET status = 'CLOSED', "
                        + "outcome_assessment = 'FAVORABLE', termination_type = 'OTHER', "
                        + "outcome_reason = 'Motivo ficticio', closed_at = now(), closed_by = ? "
                        + "WHERE id = ?", adminId, caseId))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void threeAttachmentsFromOneEmailShareOneCommunicationAndBodyOnlyEmailIsAccepted() {
        String messageId = "three-" + UUID.randomUUID() + "@example.invalid";
        List<UUID> documents = new ArrayList<>();
        for (int index = 1; index <= 3; index++) {
            byte[] content = pdf("attachment-" + index + "-" + UUID.randomUUID());
            var request = new DocumentController.EmailIngestionJson(
                    "BC-DEMO-001", "adjunto-" + index + ".pdf",
                    Base64.getEncoder().encodeToString(content), "cliente@example.invalid",
                    "Tres adjuntos", messageId, Instant.now().toString());
            ResponseEntity<JsonNode> response = internalPost(
                    "/api/internal/email-ingestion", request);
            assertThat(response.getStatusCode()).isEqualTo(HttpStatus.CREATED);
            assertAllowedOrigin(response);
            documents.add(UUID.fromString(response.getBody().path("id").asText()));
        }

        UUID communicationId = jdbc.queryForObject(
                "SELECT id FROM communications WHERE case_id = "
                        + "(SELECT id FROM cases WHERE reference = 'BC-DEMO-001') "
                        + "AND provider_message_id = ?", UUID.class, messageId);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM communications "
                        + "WHERE provider_message_id = ?", Long.class, messageId))
                .isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM documents "
                        + "WHERE id = ANY (?) AND communication_id = ?", Long.class,
                documents.toArray(UUID[]::new), communicationId)).isEqualTo(3L);

        String bodyOnlyId = "body-only-" + UUID.randomUUID() + "@example.invalid";
        var bodyOnly = new DocumentController.EmailCommunicationJson(
                "BC-DEMO-001", "cliente@example.invalid", "Consulta sin adjuntos",
                bodyOnlyId, Instant.now().toString());
        ResponseEntity<JsonNode> response = internalPost(
                "/api/internal/email-communications", bodyOnly);
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertAllowedOrigin(response);
        UUID bodyCommunication = UUID.fromString(response.getBody().path("id").asText());
        assertThat(jdbc.queryForObject(
                "SELECT count(*) FROM documents WHERE communication_id = ?",
                Long.class, bodyCommunication)).isZero();
    }

    @Test
    void dashboardClassifiesBoundariesAndIgnoresStagesForMissingNextStep() {
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        UUID deadlineCase = createCase("Fronteras de plazos");
        UUID adminId = jdbc.queryForObject("SELECT id FROM users WHERE email = ?", UUID.class,
                ADMIN_EMAIL);
        jdbc.update("INSERT INTO case_deadlines (case_id, title, deadline_type, due_at, source, "
                        + "calculation_explanation, verified_by, verified_at) VALUES "
                        + "(?, 'Vence hoy', 'PRECLUSIVE', date_trunc('day', now()), "
                        + "'Fuente ficticia', 'Cálculo manual sin verificar', NULL, NULL), "
                        + "(?, 'Vence mañana', 'LIMITATION', now() + interval '1 day', "
                        + "'Fuente ficticia', 'Cálculo manual sin verificar', NULL, NULL), "
                        + "(?, 'Otro plazo vencido hoy', 'OTHER_LEGAL', now() - interval '1 second', "
                        + "'Fuente ficticia', 'Cálculo manual sin verificar', NULL, NULL), "
                        + "(?, 'Otro plazo vence mañana', 'OTHER_LEGAL', now() + interval '1 day', "
                        + "'Fuente ficticia', 'Cálculo revisado', ?, now())",
                deadlineCase, deadlineCase, deadlineCase, deadlineCase, adminId);
        UUID overdueAction = jdbc.queryForObject("INSERT INTO case_actions "
                        + "(case_id, title, kind, due_at) VALUES "
                        + "(?, 'Actuación vencida comparable', 'OTHER', "
                        + "now() - interval '2 seconds') RETURNING id", UUID.class, deadlineCase);
        UUID upcomingAction = jdbc.queryForObject("INSERT INTO case_actions "
                        + "(case_id, title, kind, due_at) VALUES "
                        + "(?, 'Actuación próxima comparable', 'OTHER', "
                        + "now() + interval '2 days') RETURNING id", UUID.class, deadlineCase);
        UUID otherOverdue = jdbc.queryForObject("SELECT id FROM case_deadlines "
                        + "WHERE case_id = ? AND title = 'Otro plazo vencido hoy'",
                UUID.class, deadlineCase);
        UUID otherUpcoming = jdbc.queryForObject("SELECT id FROM case_deadlines "
                        + "WHERE case_id = ? AND title = 'Otro plazo vence mañana'",
                UUID.class, deadlineCase);

        UUID waitCase = createCase("Espera superada");
        jdbc.update("INSERT INTO case_waits (case_id, waiting_for, description, started_at, "
                        + "expected_at) VALUES (?, 'COURT', 'Respuesta del juzgado', "
                        + "now() - interval '5 days', now() - interval '1 day')", waitCase);

        UUID plannedOnly = createCase("Solo etapa prevista");
        jdbc.update("INSERT INTO case_stages (case_id, stage_type, route, step, authority, status) "
                        + "VALUES (?, 'APPEAL', 'CIVIL', 'APPEAL', 'Audiencia Provincial', 'PLANNED')",
                plannedOnly);
        UUID activeOnly = createCase("Solo etapa en curso");
        jdbc.update("INSERT INTO case_stages (case_id, stage_type, route, step, authority, status, "
                        + "started_at) VALUES (?, 'CRIMINAL_PROCEEDINGS', 'CRIMINAL', "
                        + "'CRIMINAL_PROCEEDING', 'Juzgado', 'IN_PROGRESS', now())", activeOnly);

        UUID clientCase = createCase("Cliente sin respuesta");
        Instant oldest = Instant.now().minus(9, ChronoUnit.DAYS)
                .truncatedTo(ChronoUnit.MILLIS);
        Instant newest = Instant.now().minus(2, ChronoUnit.DAYS)
                .truncatedTo(ChronoUnit.MILLIS);
        insertClientEmail(clientCase, "old-" + UUID.randomUUID(), oldest);
        insertClientEmail(clientCase, "new-" + UUID.randomUUID(), newest);

        ResponseEntity<JsonNode> dashboard = exchange("/api/tracking/dashboard",
                HttpMethod.GET, null, admin);
        assertThat(dashboard.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(dashboard);
        JsonNode requiresAction = dashboard.getBody().path("requiresAction");
        assertThat(requiresAction.findValuesAsText("category")).contains(
                "LEGAL_DEADLINE_OVERDUE", "LEGAL_DEADLINE_UPCOMING",
                "CLIENT_UNANSWERED", "ACTION_OVERDUE", "ACTION_UPCOMING",
                "OTHER_DEADLINE_OVERDUE", "OTHER_DEADLINE_UPCOMING");

        JsonNode today = find(requiresAction, deadlineCase, "LEGAL_DEADLINE_OVERDUE");
        JsonNode tomorrow = find(requiresAction, deadlineCase, "LEGAL_DEADLINE_UPCOMING");
        JsonNode otherToday = find(requiresAction, deadlineCase, "OTHER_DEADLINE_OVERDUE");
        JsonNode otherTomorrow = find(requiresAction, deadlineCase, "OTHER_DEADLINE_UPCOMING");
        assertThat(today.path("verified").asBoolean()).isFalse();
        assertThat(tomorrow.path("verified").asBoolean()).isFalse();
        assertThat(otherToday.path("verified").asBoolean()).isFalse();
        assertThat(otherTomorrow.path("verified").asBoolean()).isTrue();
        assertThat(otherTomorrow.path("verifiedBy").asText()).isEqualTo(adminId.toString());
        assertThat(indexOf(requiresAction, overdueAction)).isLessThan(
                indexOf(requiresAction, otherOverdue));
        assertThat(indexOf(requiresAction, otherUpcoming)).isLessThan(
                indexOf(requiresAction, upcomingAction));
        JsonNode unanswered = find(requiresAction, clientCase, "CLIENT_UNANSWERED");
        assertThat(Instant.parse(unanswered.path("sinceAt").asText())).isEqualTo(oldest);

        JsonNode wait = findByCase(dashboard.getBody().path("waiting"), waitCase);
        assertThat(wait.path("overdue").asBoolean()).isTrue();
        assertThat(dashboard.getBody().path("withoutNextStep").findValuesAsText("caseId"))
                .contains(plannedOnly.toString(), activeOnly.toString());
    }

    @Test
    void closingCaseRequiresExplicitCancellationOfOpenItemsAndIsAtomic() {
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        UUID caseId = createCase("Cierre con pendientes");
        UUID actionId = jdbc.queryForObject("INSERT INTO case_actions "
                        + "(case_id, title, kind, due_at) VALUES "
                        + "(?, 'Presentar escrito', 'FILING', now() + interval '2 days') RETURNING id",
                UUID.class, caseId);
        UUID deadlineId = jdbc.queryForObject("INSERT INTO case_deadlines "
                        + "(case_id, title, deadline_type, due_at, source, calculation_explanation) "
                        + "VALUES (?, 'Plazo judicial', 'PRECLUSIVE', now() + interval '1 day', "
                        + "'Resolución ficticia', 'Cálculo manual') RETURNING id",
                UUID.class, caseId);
        UUID waitId = jdbc.queryForObject("INSERT INTO case_waits "
                        + "(case_id, waiting_for, description, started_at, expected_at) "
                        + "VALUES (?, 'COURT', 'Respuesta del juzgado', now(), "
                        + "now() + interval '3 days') RETURNING id", UUID.class, caseId);

        var close = new TrackingService.CloseCase("FAVORABLE", "RESOLUTION",
                "Resolución ficticia favorable", null, false);
        ResponseEntity<JsonNode> rejected = post("/api/cases/" + caseId + "/close", close, admin);
        assertThat(rejected.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertThat(rejected.getBody().path("code").asText()).isEqualTo("case_has_open_items");
        assertThat(rejected.getBody().path("openItems")).hasSize(3);
        assertThat(rejected.getBody().path("openItems").findValuesAsText("type"))
                .containsExactlyInAnyOrder("ACTION", "DEADLINE", "WAIT");
        assertThat(rejected.getBody().path("openItems").findValuesAsText("id"))
                .containsExactlyInAnyOrder(actionId.toString(), deadlineId.toString(), waitId.toString());
        assertThat(rejected.getBody().path("openItems").findValuesAsText("title"))
                .contains("Presentar escrito", "Plazo judicial", "Respuesta del juzgado");
        assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE id = ?", String.class, caseId))
                .isEqualTo("ACTIVE");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_deadlines "
                + "WHERE case_id = ? AND status = 'OPEN'", Long.class, caseId)).isEqualTo(1L);

        var invalid = new TrackingService.CloseCase("FAVORABLE", "OTHER",
                "Resultado ficticio", null, true);
        ResponseEntity<JsonNode> invalidResult = post(
                "/api/cases/" + caseId + "/close", invalid, admin);
        assertThat(invalidResult.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE id = ?", String.class, caseId))
                .isEqualTo("ACTIVE");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_actions "
                + "WHERE case_id = ? AND status = 'OPEN'", Long.class, caseId)).isEqualTo(1L);

        jdbc.execute("ALTER TABLE cases ADD CONSTRAINT ck_test_forced_close_failure CHECK "
                + "(id <> '" + caseId + "'::uuid OR status <> 'CLOSED')");
        try {
            var forcedFailure = new TrackingService.CloseCase("FAVORABLE", "RESOLUTION",
                    "Resolución ficticia favorable", null, true);
            UUID adminId = jdbc.queryForObject("SELECT id FROM users WHERE email = ?",
                    UUID.class, ADMIN_EMAIL);
            Jwt jwt = Jwt.withTokenValue("test-token").header("alg", "none")
                    .subject(adminId.toString()).claim("role", "ADMIN")
                    .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(60)).build();
            assertThatThrownBy(() -> tracking.closeCase(caseId, forcedFailure, jwt))
                    .isInstanceOf(DataIntegrityViolationException.class);
            assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE id = ?",
                    String.class, caseId)).isEqualTo("ACTIVE");
            assertThat(jdbc.queryForObject("SELECT count(*) FROM case_actions "
                    + "WHERE case_id = ? AND status = 'OPEN'", Long.class, caseId)).isEqualTo(1L);
            assertThat(jdbc.queryForObject("SELECT count(*) FROM case_deadlines "
                    + "WHERE case_id = ? AND status = 'OPEN'", Long.class, caseId)).isEqualTo(1L);
            assertThat(jdbc.queryForObject("SELECT count(*) FROM case_waits "
                    + "WHERE case_id = ? AND status = 'OPEN'", Long.class, caseId)).isEqualTo(1L);
        } finally {
            jdbc.execute("ALTER TABLE cases DROP CONSTRAINT ck_test_forced_close_failure");
        }

        var confirmed = new TrackingService.CloseCase("FAVORABLE", "RESOLUTION",
                "Resolución ficticia favorable", null, true);
        ResponseEntity<JsonNode> closed = post(
                "/api/cases/" + caseId + "/close", confirmed, admin);
        assertThat(closed.getStatusCode()).isEqualTo(HttpStatus.NO_CONTENT);
        assertThat(jdbc.queryForObject("SELECT status FROM cases WHERE id = ?", String.class, caseId))
                .isEqualTo("CLOSED");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_actions "
                + "WHERE case_id = ? AND status = 'CANCELLED'", Long.class, caseId)).isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_deadlines "
                + "WHERE case_id = ? AND status = 'CANCELLED'", Long.class, caseId)).isEqualTo(1L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_waits "
                + "WHERE case_id = ? AND status = 'CANCELLED'", Long.class, caseId)).isEqualTo(1L);
    }

    @Test
    void crossCaseSourceReferencesReturnClearBadRequest() {
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        UUID targetCase = createCase("Expediente destino");
        UUID sourceCase = createCase("Expediente origen");
        UUID sourceDocument = insertDocument(sourceCase);
        UUID sourceAction = jdbc.queryForObject("INSERT INTO case_actions "
                        + "(case_id, title, kind) VALUES (?, 'Actuación ajena', 'OTHER') RETURNING id",
                UUID.class, sourceCase);

        ResponseEntity<JsonNode> action = post("/api/cases/" + targetCase + "/actions",
                new TrackingService.CreateAction("Actuación", "OTHER", null, null,
                        sourceDocument, null), admin);
        assertThat(action.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(action.getBody().path("message").asText())
                .isEqualTo("El documento de origen no pertenece al expediente");

        ResponseEntity<JsonNode> deadline = post("/api/cases/" + targetCase + "/deadlines",
                new TrackingService.CreateDeadline("Vencimiento", "OTHER_LEGAL", Instant.now(),
                        "Fuente ficticia", "Cálculo manual", sourceDocument, false), admin);
        assertThat(deadline.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(deadline.getBody().path("message").asText())
                .isEqualTo("El documento de origen no pertenece al expediente");

        ResponseEntity<JsonNode> wait = post("/api/cases/" + targetCase + "/waits",
                new TrackingService.CreateWait("OTHER", "Espera", null, null,
                        sourceAction, null), admin);
        assertThat(wait.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(wait.getBody().path("message").asText())
                .isEqualTo("La actuación de origen no pertenece al expediente");
    }

    @Test
    void trackingMutationsKeepAuditAndAccessRules() {
        String admin = login(ADMIN_EMAIL, ADMIN_PASSWORD);
        UUID caseId = createCase("API de seguimiento");

        ResponseEntity<JsonNode> firstStage = post("/api/cases/" + caseId + "/stages",
                new TrackingService.CreateStage("CRIMINAL_PROCEEDINGS", "IN_PROGRESS",
                        null, "Vía penal", null, null), admin);
        ResponseEntity<JsonNode> secondStage = post("/api/cases/" + caseId + "/stages",
                new TrackingService.CreateStage("BROKER_PLATFORM_CLAIM", "IN_PROGRESS",
                        null, "Rastreo paralelo", null, null), admin);
        assertThat(firstStage.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(secondStage.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_stages WHERE case_id = ? "
                        + "AND status = 'IN_PROGRESS'", Long.class, caseId)).isEqualTo(2L);

        ResponseEntity<JsonNode> plannedStage = post("/api/cases/" + caseId + "/stages",
                new TrackingService.CreateStage("APPEAL", "PLANNED",
                        null, "Etapa prevista", null, null), admin);
        UUID plannedStageId = UUID.fromString(plannedStage.getBody().path("id").asText());
        ResponseEntity<JsonNode> startedStage = post(
                "/api/stages/" + plannedStageId + "/start", null, admin);
        assertThat(startedStage.getBody().path("status").asText()).isEqualTo("IN_PROGRESS");
        ResponseEntity<JsonNode> suspendedStage = post(
                "/api/stages/" + plannedStageId + "/suspend",
                new TrackingService.StageTransition(
                        Instant.now().plus(7, ChronoUnit.DAYS), null), admin);
        assertThat(suspendedStage.getBody().path("status").asText()).isEqualTo("SUSPENDED");
        assertThat(suspendedStage.getBody().path("reviewAt").asText()).isNotBlank();
        ResponseEntity<JsonNode> resumedStage = post(
                "/api/stages/" + plannedStageId + "/resume", null, admin);
        assertThat(resumedStage.getBody().path("status").asText()).isEqualTo("IN_PROGRESS");
        ResponseEntity<JsonNode> completedStage = post(
                "/api/stages/" + plannedStageId + "/complete",
                new TrackingService.StageTransition(null, "Etapa finalizada"), admin);
        assertThat(completedStage.getBody().path("status").asText()).isEqualTo("COMPLETED");
        assertThat(completedStage.getBody().path("result").asText())
                .isEqualTo("Etapa finalizada");

        ResponseEntity<JsonNode> invalidSuspension = post("/api/cases/" + caseId + "/stages",
                new TrackingService.CreateStage("AEPD", "SUSPENDED", null,
                        null, null, null), admin);
        assertThat(invalidSuspension.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(invalidSuspension.getBody().path("code").asText())
                .isEqualTo("missing_review_date");

        ResponseEntity<JsonNode> unverified = post("/api/cases/" + caseId + "/deadlines",
                new TrackingService.CreateDeadline("Plazo manual", "PRECLUSIVE",
                        Instant.now().plus(2, ChronoUnit.DAYS), "Resolución ficticia",
                        "Fecha introducida a mano", null, false), admin);
        ResponseEntity<JsonNode> verified = post("/api/cases/" + caseId + "/deadlines",
                new TrackingService.CreateDeadline("Plazo comprobado", "LIMITATION",
                        Instant.now().plus(3, ChronoUnit.DAYS), "Norma ficticia",
                        "Cómputo revisado manualmente", null, true), admin);
        assertThat(unverified.getBody().path("verified").asBoolean()).isFalse();
        assertThat(verified.getBody().path("verified").asBoolean()).isTrue();
        assertThat(verified.getBody().path("verifiedBy").asText()).isNotBlank();
        assertThat(verified.getBody().path("verifiedAt").asText()).isNotBlank();

        UUID unverifiedId = UUID.fromString(unverified.getBody().path("id").asText());
        ResponseEntity<JsonNode> firstVerification = post(
                "/api/deadlines/" + unverifiedId + "/verify", null, admin);
        String verifiedBy = firstVerification.getBody().path("verifiedBy").asText();
        String verifiedAt = firstVerification.getBody().path("verifiedAt").asText();
        ResponseEntity<JsonNode> repeatedVerification = post(
                "/api/deadlines/" + unverifiedId + "/verify", null, admin);
        assertThat(repeatedVerification.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertThat(repeatedVerification.getBody().path("code").asText())
                .isEqualTo("deadline_not_verifiable");
        assertThat(jdbc.queryForMap("SELECT verified_by, verified_at FROM case_deadlines WHERE id = ?",
                unverifiedId)).containsEntry("verified_by", UUID.fromString(verifiedBy));
        assertThat(jdbc.queryForObject("SELECT verified_at FROM case_deadlines WHERE id = ?",
                Timestamp.class, unverifiedId).toInstant()).isEqualTo(Instant.parse(verifiedAt));

        UUID closedDeadline = jdbc.queryForObject("INSERT INTO case_deadlines "
                        + "(case_id, title, deadline_type, due_at, source, calculation_explanation) "
                        + "VALUES (?, 'Plazo cerrado', 'OTHER_LEGAL', now() + interval '1 day', "
                        + "'Fuente ficticia', 'Cálculo manual') RETURNING id", UUID.class, caseId);
        post("/api/deadlines/" + closedDeadline + "/complete", null, admin);
        ResponseEntity<JsonNode> closedVerification = post(
                "/api/deadlines/" + closedDeadline + "/verify", null, admin);
        assertThat(closedVerification.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
        assertThat(closedVerification.getBody().path("code").asText())
                .isEqualTo("deadline_not_verifiable");

        UUID firstCommunication = insertClientEmail(caseId,
                "response-1-" + UUID.randomUUID(), Instant.now().minus(2, ChronoUnit.DAYS));
        UUID secondCommunication = insertClientEmail(caseId,
                "response-2-" + UUID.randomUUID(), Instant.now().minus(1, ChronoUnit.DAYS));
        long outboundBefore = jdbc.queryForObject("SELECT count(*) FROM communications "
                + "WHERE case_id = ? AND direction = 'OUTBOUND'", Long.class, caseId);
        ResponseEntity<JsonNode> registered = post("/api/cases/" + caseId + "/responses",
                new TrackingService.RegisterResponse(Instant.now(), "PHONE",
                        List.of(firstCommunication, secondCommunication), "Llamada anotada"), admin);
        assertThat(registered.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(registered.getBody().path("communicationIds")).hasSize(2);
        assertThat(registered.getBody().path("registeredBy").asText()).isNotBlank();
        assertThat(jdbc.queryForObject("SELECT count(*) FROM communications "
                + "WHERE case_id = ? AND direction = 'OUTBOUND'", Long.class, caseId))
                .isEqualTo(outboundBefore);

        ResponseEntity<JsonNode> duplicateResponse = post(
                "/api/cases/" + caseId + "/responses",
                new TrackingService.RegisterResponse(Instant.now(), "EMAIL",
                        List.of(firstCommunication), null), admin);
        assertThat(duplicateResponse.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
        assertThat(duplicateResponse.getBody().path("code").asText())
                .isEqualTo("communication_already_answered");

        UUID responseId = UUID.fromString(registered.getBody().path("id").asText());
        ResponseEntity<JsonNode> undone = post("/api/responses/" + responseId + "/undo",
                new TrackingService.UndoResponse("Anotación errónea"), admin);
        assertThat(undone.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(undone.getBody().path("undoneBy").asText()).isNotBlank();
        assertThat(undone.getBody().path("undoneAt").asText()).isNotBlank();

        ResponseEntity<JsonNode> tracking = exchange("/api/cases/" + caseId + "/tracking",
                HttpMethod.GET, null, admin);
        assertThat(tracking.getBody().path("deadlines").findValues("verified"))
                .extracting(JsonNode::asBoolean).contains(false, true);

        String lawyerEmail = "lawyer-" + UUID.randomUUID() + "@example.invalid";
        String lawyerPassword = UUID.randomUUID().toString();
        UUID lawyerId = jdbc.queryForObject("INSERT INTO users "
                        + "(email, password_hash, name, role) VALUES (?, ?, 'Abogada', 'LAWYER') "
                        + "RETURNING id", UUID.class, lawyerEmail,
                passwords.encode(lawyerPassword));
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access "
                + "WHERE case_id = ? AND user_id = ?", Long.class, caseId, lawyerId)).isZero();
        String lawyer = login(lawyerEmail, lawyerPassword);
        ResponseEntity<JsonNode> denied = exchange("/api/cases/" + caseId + "/tracking",
                HttpMethod.GET, null, lawyer);
        assertThat(denied.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
        ResponseEntity<JsonNode> visibleCases = exchange("/api/cases", HttpMethod.GET,
                null, lawyer);
        assertThat(visibleCases.getBody().findValuesAsText("id"))
                .doesNotContain(caseId.toString());

        UUID futureCase = createCase("Expediente posterior al alta");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM case_access "
                + "WHERE case_id = ? AND user_id = ?", Long.class, futureCase, lawyerId))
                .isEqualTo(1L);

        String otherAdminEmail = "admin-" + UUID.randomUUID() + "@example.invalid";
        String otherAdminPassword = UUID.randomUUID().toString();
        jdbc.update("INSERT INTO users (email, password_hash, name, role) "
                        + "VALUES (?, ?, 'Administración sin acceso', 'ADMIN')",
                otherAdminEmail, passwords.encode(otherAdminPassword));
        ResponseEntity<JsonNode> adminDenied = exchange("/api/cases/" + futureCase + "/tracking",
                HttpMethod.GET, null, login(otherAdminEmail, otherAdminPassword));
        assertThat(adminDenied.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
    }

    private UUID createCase(String title) {
        UUID clientId = UUID.randomUUID();
        UUID caseId = UUID.randomUUID();
        String suffix = UUID.randomUUID().toString().replace("-", "")
                .substring(0, 8).toUpperCase();
        jdbc.update("INSERT INTO clients (id, reference, first_name, last_name, email) "
                        + "VALUES (?, ?, 'Persona', 'Ficticia', ?)", clientId,
                "CL-TEST-" + suffix, "persona-" + suffix + "@example.invalid");
        jdbc.update("INSERT INTO cases (id, reference, client_id, title, case_type, status, description) "
                        + "VALUES (?, ?, ?, ?, 'BANK_FRAUD', 'ACTIVE', 'Dato ficticio de prueba')",
                caseId, "BC-T" + suffix.substring(0, 3) + "-"
                        + String.format("%03d", Math.abs(suffix.hashCode()) % 1000),
                clientId, title);
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                        + "SELECT ?, id FROM users WHERE email = ? ON CONFLICT DO NOTHING",
                caseId, ADMIN_EMAIL);
        return caseId;
    }

    private UUID insertDocument(UUID caseId) {
        UUID documentId = UUID.randomUUID();
        String sha = UUID.randomUUID().toString().replace("-", "")
                + UUID.randomUUID().toString().replace("-", "");
        jdbc.update("INSERT INTO documents (id, case_id, original_filename, stored_filename, "
                        + "mime_type, file_size, sha256, storage_path, source, status) "
                        + "VALUES (?, ?, 'fuente.pdf', ?, 'application/pdf', 1, ?, ?, 'PORTAL', "
                        + "'RECEIVED')", documentId, caseId, documentId + ".pdf", sha,
                "originals/" + caseId + "/" + documentId + ".pdf");
        return documentId;
    }

    private UUID insertClientEmail(UUID caseId, String messageId, Instant occurredAt) {
        return jdbc.queryForObject("INSERT INTO communications (case_id, direction, channel, "
                        + "counterparty_type, occurred_at, sender, subject, provider_message_id) "
                        + "VALUES (?, 'INBOUND', 'EMAIL', 'CLIENT', ?, 'cliente@example.invalid', "
                        + "'Consulta ficticia', ?) RETURNING id", UUID.class, caseId,
                Timestamp.from(occurredAt), messageId);
    }

    private JsonNode find(JsonNode items, UUID caseId, String category) {
        for (JsonNode item : items) {
            if (caseId.toString().equals(item.path("caseId").asText())
                    && category.equals(item.path("category").asText())) {
                return item;
            }
        }
        throw new AssertionError("No se encontró " + category + " para " + caseId);
    }

    private int indexOf(JsonNode items, UUID itemId) {
        for (int index = 0; index < items.size(); index++) {
            if (itemId.toString().equals(items.get(index).path("itemId").asText())) {
                return index;
            }
        }
        throw new AssertionError("No se encontró el elemento " + itemId);
    }

    private JsonNode findByCase(JsonNode items, UUID caseId) {
        for (JsonNode item : items) {
            if (caseId.toString().equals(item.path("caseId").asText())) {
                return item;
            }
        }
        throw new AssertionError("No se encontró el expediente " + caseId);
    }

    private ResponseEntity<JsonNode> internalPost(String path, Object body) {
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set(InternalTokenAuthenticationFilter.HEADER_NAME, INTERNAL_TOKEN);
        return http.exchange(path, HttpMethod.POST, new HttpEntity<>(body, headers),
                JsonNode.class);
    }

    private ResponseEntity<JsonNode> post(String path, Object body, String cookie) {
        return exchange(path, HttpMethod.POST, body, cookie);
    }

    private ResponseEntity<JsonNode> exchange(String path, HttpMethod method, Object body,
            String cookie) {
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        if (cookie != null) {
            headers.add(HttpHeaders.COOKIE, cookie);
        }
        return http.exchange(path, method, new HttpEntity<>(body, headers), JsonNode.class);
    }

    private String login(String email, String password) {
        HttpHeaders headers = originHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        ResponseEntity<JsonNode> response = http.postForEntity("/api/auth/login",
                new HttpEntity<>(new AuthController.LoginRequest(email, password), headers),
                JsonNode.class);
        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertAllowedOrigin(response);
        return response.getHeaders().getFirst(HttpHeaders.SET_COOKIE).split(";", 2)[0];
    }

    private HttpHeaders originHeaders() {
        HttpHeaders headers = new HttpHeaders();
        headers.setOrigin(ORIGIN);
        return headers;
    }

    private byte[] pdf(String marker) {
        return ("%PDF-1.7\n% BriefCite test " + marker
                + "\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n")
                .getBytes(StandardCharsets.US_ASCII);
    }

    private void assertAllowedOrigin(ResponseEntity<?> response) {
        assertThat(response.getHeaders().getAccessControlAllowOrigin()).isEqualTo(ORIGIN);
    }
}
