package com.briefcite.api;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class TrackingService {
    private static final Set<String> STAGE_CREATE_STATUSES =
            Set.of("PLANNED", "IN_PROGRESS", "SUSPENDED");
    private static final Set<String> ACTION_KINDS =
            Set.of("FILING", "CLIENT_CONTACT", "EVIDENCE", "HEARING", "INTERNAL", "OTHER");
    private static final Set<String> DEADLINE_TYPES =
            Set.of("PRECLUSIVE", "LIMITATION", "OTHER_LEGAL");
    private static final Set<String> WAITING_FOR = Set.of(
            "CLIENT", "BANK", "COURT", "COUNTERPARTY", "AUTHORITY", "PLATFORM", "EXPERT", "OTHER");
    private static final Set<String> CHANNELS =
            Set.of("EMAIL", "PHONE", "WHATSAPP", "PORTAL", "IN_PERSON", "OTHER");
    private static final Set<String> ASSESSMENTS = Set.of(
            "FAVORABLE", "PARTIALLY_FAVORABLE", "UNFAVORABLE", "NO_DECISION_ON_MERITS");
    private static final Set<String> TERMINATIONS = Set.of(
            "RESOLUTION", "SETTLEMENT", "ENTITY_RECTIFICATION", "WITHDRAWAL", "OTHER");

    private final JdbcTemplate jdbc;
    private final CaseAccessService access;
    private final CommunicationService communications;
    private final StageTemplateCatalog templates;

    public TrackingService(JdbcTemplate jdbc, CaseAccessService access,
            CommunicationService communications, StageTemplateCatalog templates) {
        this.jdbc = jdbc;
        this.access = access;
        this.communications = communications;
        this.templates = templates;
    }

    public record Dashboard(List<AttentionItem> requiresAction, List<WaitingItem> waiting,
            List<CaseWithoutNextStep> withoutNextStep, Instant calculatedAt,
            int upcomingWindowDays) {}
    public record AttentionItem(String category, UUID caseId, String caseReference,
            String caseTitle, UUID itemId, String title, Instant dueAt, Instant sinceAt,
            boolean verified, UUID verifiedBy, Instant verifiedAt) {}
    public record WaitingItem(UUID id, UUID caseId, String caseReference, String caseTitle,
            String waitingFor, String description, Instant startedAt, Instant expectedAt,
            boolean overdue) {}
    public record CaseWithoutNextStep(UUID caseId, String caseReference, String caseTitle,
            String matter) {}
    public record OpenItem(String type, UUID id, String title, Instant dueAt) {}

    public static final class CaseHasOpenItemsException extends RuntimeException {
        private final List<OpenItem> openItems;

        CaseHasOpenItemsException(List<OpenItem> openItems) {
            super("El expediente tiene elementos abiertos");
            this.openItems = List.copyOf(openItems);
        }

        public List<OpenItem> openItems() {
            return openItems;
        }
    }
    public record StageView(UUID id, String stageType, String route, String step,
            String authority, String status, Instant startedAt, Instant endedAt,
            Instant reviewAt, String result, String notes) {}
    public record ActionView(UUID id, String title, String kind, UUID assigneeId,
            Instant dueAt, String status, Instant completedAt, UUID sourceDocumentId,
            String notes, boolean overdue) {}
    public record DeadlineView(UUID id, String title, String deadlineType, Instant dueAt,
            String source, String calculationExplanation, String status, boolean verified,
            UUID verifiedBy, Instant verifiedAt, Instant completedAt,
            UUID sourceDocumentId, boolean overdue) {}
    public record WaitView(UUID id, String waitingFor, String description, Instant startedAt,
            Instant expectedAt, String status, Instant closedAt, UUID sourceActionId,
            String notes, boolean overdue) {}
    public record ResponseView(UUID id, UUID registeredBy, Instant respondedAt, String channel,
            String note, List<UUID> communicationIds, Instant undoneAt, UUID undoneBy,
            String undoNote) {}
    public record CaseTrackingView(UUID caseId, List<StageView> stages, List<ActionView> actions,
            List<DeadlineView> deadlines, List<WaitView> waits,
            List<CommunicationService.CommunicationView> communications,
            List<ResponseView> responses) {}

    public record CreateStage(String stageType, String status, Instant reviewAt, String notes,
            UUID previousStageId, String previousResult) {}
    public record StageTransition(Instant reviewAt, String result) {}
    public record CreateAction(String title, String kind, UUID assigneeId, Instant dueAt,
            UUID sourceDocumentId, String notes) {}
    public record CreateDeadline(String title, String deadlineType, Instant dueAt, String source,
            String calculationExplanation, UUID sourceDocumentId, boolean verified) {}
    public record CreateWait(String waitingFor, String description, Instant startedAt,
            Instant expectedAt, UUID sourceActionId, String notes) {}
    public record RegisterResponse(Instant respondedAt, String channel,
            List<UUID> communicationIds, String note) {}
    public record UndoResponse(String note) {}
    public record CloseCase(String assessment, String terminationType, String reason,
            String otherExplanation, boolean cancelOpenItems) {}

    public Dashboard dashboard(Jwt jwt) {
        UUID userId = access.userId(jwt);
        List<AttentionItem> attention = jdbc.query("""
                WITH accessible AS (
                    SELECT c.id, c.reference, c.title
                    FROM cases c JOIN case_access ca ON ca.case_id = c.id
                    WHERE ca.user_id = ? AND c.status = 'ACTIVE'
                ), items AS (
                    SELECT 1 AS priority, 'LEGAL_DEADLINE_OVERDUE' AS category,
                           c.id AS case_id, c.reference, c.title AS case_title,
                           d.id AS item_id, d.title, d.due_at, NULL::timestamptz AS since_at,
                           (d.verified_at IS NOT NULL) AS verified, d.verified_by, d.verified_at
                    FROM accessible c JOIN case_deadlines d ON d.case_id = c.id
                    WHERE d.status = 'OPEN' AND d.deadline_type IN ('PRECLUSIVE', 'LIMITATION')
                      AND d.due_at < now()
                    UNION ALL
                    SELECT 2, 'LEGAL_DEADLINE_UPCOMING', c.id, c.reference, c.title,
                           d.id, d.title, d.due_at, NULL::timestamptz,
                           (d.verified_at IS NOT NULL), d.verified_by, d.verified_at
                    FROM accessible c JOIN case_deadlines d ON d.case_id = c.id
                    WHERE d.status = 'OPEN' AND d.deadline_type IN ('PRECLUSIVE', 'LIMITATION')
                      AND d.due_at >= now() AND d.due_at <= now() + interval '7 days'
                    UNION ALL
                    SELECT 3, 'CLIENT_UNANSWERED', c.id, c.reference, c.title,
                           NULL::uuid, 'Cliente pendiente de respuesta', NULL::timestamptz,
                           min(comm.occurred_at), false, NULL::uuid, NULL::timestamptz
                    FROM accessible c JOIN communications comm ON comm.case_id = c.id
                    WHERE comm.direction = 'INBOUND' AND comm.counterparty_type = 'CLIENT'
                      AND NOT EXISTS (
                          SELECT 1 FROM response_registration_communications link
                          JOIN response_registrations response
                            ON response.id = link.response_registration_id
                          WHERE link.communication_id = comm.id AND response.undone_at IS NULL
                      )
                    GROUP BY c.id, c.reference, c.title
                    UNION ALL
                    SELECT 4, 'ACTION_OVERDUE', c.id, c.reference, c.title,
                           a.id, a.title, a.due_at, NULL::timestamptz,
                           false, NULL::uuid, NULL::timestamptz
                    FROM accessible c JOIN case_actions a ON a.case_id = c.id
                    WHERE a.status = 'OPEN' AND a.due_at < now()
                    UNION ALL
                    SELECT 4, 'OTHER_DEADLINE_OVERDUE', c.id, c.reference, c.title,
                           d.id, d.title, d.due_at, NULL::timestamptz,
                           (d.verified_at IS NOT NULL), d.verified_by, d.verified_at
                    FROM accessible c JOIN case_deadlines d ON d.case_id = c.id
                    WHERE d.status = 'OPEN' AND d.deadline_type = 'OTHER_LEGAL'
                      AND d.due_at < now()
                    UNION ALL
                    SELECT 5, 'ACTION_UPCOMING', c.id, c.reference, c.title,
                           a.id, a.title, a.due_at, NULL::timestamptz,
                           false, NULL::uuid, NULL::timestamptz
                    FROM accessible c JOIN case_actions a ON a.case_id = c.id
                    WHERE a.status = 'OPEN' AND a.due_at >= now()
                      AND a.due_at <= now() + interval '7 days'
                    UNION ALL
                    SELECT 5, 'OTHER_DEADLINE_UPCOMING', c.id, c.reference, c.title,
                           d.id, d.title, d.due_at, NULL::timestamptz,
                           (d.verified_at IS NOT NULL), d.verified_by, d.verified_at
                    FROM accessible c JOIN case_deadlines d ON d.case_id = c.id
                    WHERE d.status = 'OPEN' AND d.deadline_type = 'OTHER_LEGAL'
                      AND d.due_at >= now() AND d.due_at <= now() + interval '7 days'
                )
                SELECT * FROM items
                ORDER BY priority, coalesce(due_at, since_at), reference, item_id
                """, this::attentionRow, userId);

        List<WaitingItem> waiting = jdbc.query("""
                SELECT w.id, c.id AS case_id, c.reference, c.title AS case_title,
                       w.waiting_for, w.description, w.started_at, w.expected_at,
                       (w.expected_at IS NOT NULL AND w.expected_at < now()) AS overdue
                FROM case_waits w JOIN cases c ON c.id = w.case_id
                JOIN case_access ca ON ca.case_id = c.id
                WHERE ca.user_id = ? AND c.status = 'ACTIVE' AND w.status = 'OPEN'
                ORDER BY overdue DESC, w.expected_at NULLS LAST, w.started_at, w.id
                """, this::waitingRow, userId);

        List<CaseWithoutNextStep> withoutNext = jdbc.query("""
                SELECT c.id, c.reference, c.title, c.case_type
                FROM cases c JOIN case_access ca ON ca.case_id = c.id
                WHERE ca.user_id = ? AND c.status = 'ACTIVE'
                  AND NOT EXISTS (SELECT 1 FROM case_actions a
                                  WHERE a.case_id = c.id AND a.status = 'OPEN')
                  AND NOT EXISTS (SELECT 1 FROM case_waits w
                                  WHERE w.case_id = c.id AND w.status = 'OPEN')
                  AND NOT EXISTS (SELECT 1 FROM case_deadlines d
                                  WHERE d.case_id = c.id AND d.status = 'OPEN')
                ORDER BY c.reference
                """, (rs, row) -> new CaseWithoutNextStep(
                        rs.getObject("id", UUID.class), rs.getString("reference"),
                        rs.getString("title"), rs.getString("case_type")), userId);
        return new Dashboard(attention, waiting, withoutNext, Instant.now(), 7);
    }

    public CaseTrackingView tracking(UUID caseId, Jwt jwt) {
        access.requireCase(caseId, jwt);
        UUID userId = access.userId(jwt);
        List<StageView> stages = jdbc.query("""
                SELECT s.* FROM case_stages s JOIN case_access a ON a.case_id = s.case_id
                WHERE s.case_id = ? AND a.user_id = ?
                ORDER BY s.created_at, s.id
                """, this::stageRow, caseId, userId);
        List<ActionView> actions = jdbc.query("""
                SELECT a.*, (a.status = 'OPEN' AND a.due_at < now()) AS overdue
                FROM case_actions a JOIN case_access ca ON ca.case_id = a.case_id
                WHERE a.case_id = ? AND ca.user_id = ?
                ORDER BY (a.status = 'OPEN') DESC, a.due_at NULLS LAST, a.created_at
                """, this::actionRow, caseId, userId);
        List<DeadlineView> deadlines = jdbc.query("""
                SELECT d.*, (d.status = 'OPEN' AND d.due_at < now()) AS overdue
                FROM case_deadlines d JOIN case_access ca ON ca.case_id = d.case_id
                WHERE d.case_id = ? AND ca.user_id = ?
                ORDER BY (d.status = 'OPEN') DESC, d.due_at, d.created_at
                """, this::deadlineRow, caseId, userId);
        List<WaitView> waits = jdbc.query("""
                SELECT w.*, (w.status = 'OPEN' AND w.expected_at < now()) AS overdue
                FROM case_waits w JOIN case_access ca ON ca.case_id = w.case_id
                WHERE w.case_id = ? AND ca.user_id = ?
                ORDER BY (w.status = 'OPEN') DESC, w.expected_at NULLS LAST, w.started_at
                """, this::waitRow, caseId, userId);
        List<ResponseView> responses = responseViews(caseId, userId);
        return new CaseTrackingView(caseId, stages, actions, deadlines, waits,
                communications.forCase(caseId, userId), responses);
    }

    @Transactional
    public StageView createStage(UUID caseId, CreateStage request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        requireActiveCaseLocked(caseId);
        require(request != null, "invalid_stage", "Faltan los datos de la etapa");
        var template = templates.require(request.stageType());
        String status = request.status() == null ? "IN_PROGRESS" : request.status();
        require(STAGE_CREATE_STATUSES.contains(status), "invalid_stage_status",
                "El estado inicial de la etapa no es válido");
        require(!"SUSPENDED".equals(status) || request.reviewAt() != null,
                "missing_review_date", "Una etapa suspendida necesita fecha de revisión");
        require("SUSPENDED".equals(status) || request.reviewAt() == null,
                "unexpected_review_date",
                "La fecha de revisión solo corresponde a una etapa suspendida");
        if (request.previousStageId() != null) {
            int changed = jdbc.update("UPDATE case_stages SET status = 'COMPLETED', ended_at = now(), "
                            + "review_at = NULL, result = ?, updated_at = now() "
                            + "WHERE id = ? AND case_id = ? AND status IN ('IN_PROGRESS', 'SUSPENDED')",
                    requiredText(request.previousResult(), "previousResult"),
                    request.previousStageId(), caseId);
            require(changed == 1, "previous_stage_not_active",
                    "La etapa anterior no está activa o no pertenece al expediente");
        }
        Instant started = "PLANNED".equals(status) ? null : Instant.now();
        return jdbc.query("INSERT INTO case_stages (case_id, stage_type, route, step, authority, "
                        + "status, started_at, review_at, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        + "RETURNING *", this::stageRow, caseId, template.type(), template.route(),
                template.step(), template.defaultAuthority(), status, timestamp(started),
                timestamp(request.reviewAt()), request.notes()).getFirst();
    }

    @Transactional
    public StageView transitionStage(UUID stageId, String transition,
            StageTransition request, Jwt jwt) {
        UUID caseId = requireAccessibleItem("case_stages", stageId, jwt);
        String sql;
        Object[] parameters;
        switch (transition) {
            case "START" -> {
                sql = "UPDATE case_stages SET status = 'IN_PROGRESS', started_at = now(), "
                        + "updated_at = now() WHERE id = ? AND case_id = ? AND status = 'PLANNED' "
                        + "RETURNING *";
                parameters = new Object[] {stageId, caseId};
            }
            case "SUSPEND" -> {
                require(request != null && request.reviewAt() != null,
                        "missing_review_date",
                        "Una etapa suspendida necesita fecha de revisión");
                sql = "UPDATE case_stages SET status = 'SUSPENDED', review_at = ?, "
                        + "updated_at = now() WHERE id = ? AND case_id = ? "
                        + "AND status = 'IN_PROGRESS' RETURNING *";
                parameters = new Object[] {Timestamp.from(request.reviewAt()), stageId, caseId};
            }
            case "RESUME" -> {
                sql = "UPDATE case_stages SET status = 'IN_PROGRESS', review_at = NULL, "
                        + "updated_at = now() WHERE id = ? AND case_id = ? "
                        + "AND status = 'SUSPENDED' RETURNING *";
                parameters = new Object[] {stageId, caseId};
            }
            case "COMPLETE" -> {
                String result = requiredText(request == null ? null : request.result(), "result");
                sql = "UPDATE case_stages SET status = 'COMPLETED', ended_at = now(), "
                        + "review_at = NULL, result = ?, updated_at = now() "
                        + "WHERE id = ? AND case_id = ? AND status IN ('IN_PROGRESS', 'SUSPENDED') "
                        + "RETURNING *";
                parameters = new Object[] {result, stageId, caseId};
            }
            case "CANCEL" -> {
                sql = "UPDATE case_stages SET status = 'CANCELLED', "
                        + "started_at = coalesce(started_at, now()), ended_at = now(), "
                        + "review_at = NULL, result = ?, updated_at = now() "
                        + "WHERE id = ? AND case_id = ? "
                        + "AND status IN ('PLANNED', 'IN_PROGRESS', 'SUSPENDED') RETURNING *";
                parameters = new Object[] {request == null ? null : request.result(),
                        stageId, caseId};
            }
            default -> throw new IllegalArgumentException("Unsupported stage transition");
        }
        return jdbc.query(sql, this::stageRow, parameters).stream().findFirst()
                .orElseThrow(() -> conflict("invalid_stage_transition",
                        "La etapa ya no admite esa transición"));
    }

    @Transactional
    public ActionView createAction(UUID caseId, CreateAction request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        requireActiveCaseLocked(caseId);
        require(request != null && ACTION_KINDS.contains(request.kind()), "invalid_action",
                "Los datos de la actuación no son válidos");
        if (request.sourceDocumentId() != null) {
            requireDocumentBelongsToCase(request.sourceDocumentId(), caseId);
        }
        if (request.assigneeId() != null) {
            Long eligible = jdbc.queryForObject("SELECT count(*) FROM users u "
                            + "JOIN case_access access ON access.user_id = u.id "
                            + "WHERE u.id = ? AND u.enabled AND access.case_id = ?",
                    Long.class, request.assigneeId(), caseId);
            require(eligible != null && eligible == 1, "invalid_assignee",
                    "La persona asignada no está habilitada para este expediente");
        }
        return jdbc.query("INSERT INTO case_actions (case_id, title, kind, assignee_id, due_at, "
                        + "source_document_id, notes) VALUES (?, ?, ?, ?, ?, ?, ?) "
                        + "RETURNING *, false AS overdue", this::actionRow, caseId,
                requiredText(request.title(), "title"), request.kind(), request.assigneeId(),
                timestamp(request.dueAt()), request.sourceDocumentId(), request.notes()).getFirst();
    }

    @Transactional
    public ActionView finishAction(UUID actionId, boolean cancel, Jwt jwt) {
        UUID caseId = requireAccessibleItem("case_actions", actionId, jwt);
        return jdbc.query("UPDATE case_actions SET status = ?, completed_at = now(), updated_at = now() "
                        + "WHERE id = ? AND case_id = ? AND status = 'OPEN' "
                        + "RETURNING *, false AS overdue", this::actionRow,
                cancel ? "CANCELLED" : "COMPLETED", actionId, caseId).stream().findFirst()
                .orElseThrow(() -> conflict("action_not_open", "La actuación ya no está abierta"));
    }

    @Transactional
    public DeadlineView createDeadline(UUID caseId, CreateDeadline request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        requireActiveCaseLocked(caseId);
        require(request != null && DEADLINE_TYPES.contains(request.deadlineType())
                        && request.dueAt() != null,
                "invalid_deadline", "Los datos del vencimiento no son válidos");
        if (request.sourceDocumentId() != null) {
            requireDocumentBelongsToCase(request.sourceDocumentId(), caseId);
        }
        UUID userId = request.verified() ? access.userId(jwt) : null;
        Instant verifiedAt = request.verified() ? Instant.now() : null;
        return jdbc.query("INSERT INTO case_deadlines (case_id, title, deadline_type, due_at, "
                        + "source, calculation_explanation, verified_by, verified_at, "
                        + "source_document_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        + "RETURNING *, (due_at < now()) AS overdue", this::deadlineRow, caseId,
                requiredText(request.title(), "title"), request.deadlineType(),
                Timestamp.from(request.dueAt()), requiredText(request.source(), "source"),
                requiredText(request.calculationExplanation(), "calculationExplanation"),
                userId, timestamp(verifiedAt), request.sourceDocumentId()).getFirst();
    }

    @Transactional
    public DeadlineView verifyDeadline(UUID deadlineId, Jwt jwt) {
        UUID caseId = requireAccessibleItem("case_deadlines", deadlineId, jwt);
        return jdbc.query("UPDATE case_deadlines SET verified_by = ?, verified_at = now(), "
                        + "updated_at = now() WHERE id = ? AND case_id = ? "
                        + "AND verified_at IS NULL AND status = 'OPEN' "
                        + "RETURNING *, (due_at < now()) AS overdue",
                this::deadlineRow, access.userId(jwt), deadlineId, caseId).stream().findFirst()
                .orElseThrow(() -> conflict("deadline_not_verifiable",
                        "El vencimiento ya estaba verificado o ya no está abierto"));
    }

    @Transactional
    public DeadlineView finishDeadline(UUID deadlineId, boolean cancel, Jwt jwt) {
        UUID caseId = requireAccessibleItem("case_deadlines", deadlineId, jwt);
        return jdbc.query("UPDATE case_deadlines SET status = ?, completed_at = now(), "
                        + "updated_at = now() WHERE id = ? AND case_id = ? AND status = 'OPEN' "
                        + "RETURNING *, false AS overdue", this::deadlineRow,
                cancel ? "CANCELLED" : "COMPLETED", deadlineId, caseId).stream().findFirst()
                .orElseThrow(() -> conflict("deadline_not_open", "El vencimiento ya no está abierto"));
    }

    @Transactional
    public WaitView createWait(UUID caseId, CreateWait request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        requireActiveCaseLocked(caseId);
        require(request != null && WAITING_FOR.contains(request.waitingFor()), "invalid_wait",
                "Los datos de la espera no son válidos");
        if (request.sourceActionId() != null) {
            requireActionBelongsToCase(request.sourceActionId(), caseId);
        }
        Instant started = request.startedAt() == null ? Instant.now() : request.startedAt();
        return jdbc.query("INSERT INTO case_waits (case_id, waiting_for, description, started_at, "
                        + "expected_at, source_action_id, notes) VALUES (?, ?, ?, ?, ?, ?, ?) "
                        + "RETURNING *, (expected_at < now()) AS overdue", this::waitRow, caseId,
                request.waitingFor(), requiredText(request.description(), "description"),
                Timestamp.from(started), timestamp(request.expectedAt()), request.sourceActionId(),
                request.notes()).getFirst();
    }

    @Transactional
    public WaitView finishWait(UUID waitId, boolean cancel, Jwt jwt) {
        UUID caseId = requireAccessibleItem("case_waits", waitId, jwt);
        return jdbc.query("UPDATE case_waits SET status = ?, closed_at = now(), updated_at = now() "
                        + "WHERE id = ? AND case_id = ? AND status = 'OPEN' "
                        + "RETURNING *, false AS overdue", this::waitRow,
                cancel ? "CANCELLED" : "RECEIVED", waitId, caseId).stream().findFirst()
                .orElseThrow(() -> conflict("wait_not_open", "La espera ya no está abierta"));
    }

    @Transactional
    public ResponseView registerResponse(UUID caseId, RegisterResponse request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        require(request != null && CHANNELS.contains(request.channel())
                        && request.communicationIds() != null && !request.communicationIds().isEmpty(),
                "invalid_response", "Debe indicar el canal y las comunicaciones atendidas");
        List<UUID> communicationIds =
                request.communicationIds().stream().distinct().sorted().toList();
        for (UUID communicationId : communicationIds) {
            List<UUID> eligible = jdbc.queryForList("SELECT id FROM communications "
                            + "WHERE case_id = ? AND id = ? AND direction = 'INBOUND' FOR UPDATE",
                    UUID.class, caseId, communicationId);
            require(eligible.size() == 1, "invalid_response_communications",
                    "Alguna comunicación no es entrante o no pertenece al expediente");
            Long activeResponses = jdbc.queryForObject(
                    "SELECT count(*) FROM response_registration_communications link "
                            + "JOIN response_registrations response "
                            + "ON response.id = link.response_registration_id "
                            + "WHERE link.communication_id = ? AND response.undone_at IS NULL",
                    Long.class, communicationId);
            require(activeResponses != null && activeResponses == 0,
                    "communication_already_answered",
                    "Alguna comunicación ya figura como atendida");
        }
        UUID responseId = jdbc.queryForObject("INSERT INTO response_registrations "
                        + "(case_id, registered_by, responded_at, channel, note) "
                        + "VALUES (?, ?, ?, ?, ?) RETURNING id", UUID.class, caseId,
                access.userId(jwt), timestamp(request.respondedAt() == null
                        ? Instant.now() : request.respondedAt()), request.channel(), request.note());
        for (UUID communicationId : communicationIds) {
            jdbc.update("INSERT INTO response_registration_communications "
                            + "(response_registration_id, communication_id, case_id) VALUES (?, ?, ?)",
                    responseId, communicationId, caseId);
        }
        return responseViews(caseId, access.userId(jwt)).stream()
                .filter(response -> response.id().equals(responseId)).findFirst().orElseThrow();
    }

    @Transactional
    public ResponseView undoResponse(UUID responseId, UndoResponse request, Jwt jwt) {
        UUID caseId = requireAccessibleItem("response_registrations", responseId, jwt);
        int updated = jdbc.update("UPDATE response_registrations SET undone_at = now(), undone_by = ?, "
                        + "undo_note = ? WHERE id = ? AND case_id = ? AND undone_at IS NULL",
                access.userId(jwt), request == null ? null : request.note(), responseId, caseId);
        require(updated == 1, "response_already_undone", "La respuesta ya estaba deshecha");
        return responseViews(caseId, access.userId(jwt)).stream()
                .filter(response -> response.id().equals(responseId)).findFirst().orElseThrow();
    }

    @Transactional
    public void closeCase(UUID caseId, CloseCase request, Jwt jwt) {
        access.requireCase(caseId, jwt);
        require(request != null && ASSESSMENTS.contains(request.assessment())
                        && TERMINATIONS.contains(request.terminationType()),
                "invalid_outcome", "La valoración o la forma de terminación no son válidas");
        String reason = requiredText(request.reason(), "reason");
        String otherExplanation = "OTHER".equals(request.terminationType())
                ? requiredText(request.otherExplanation(), "otherExplanation") : null;
        requireActiveCaseLocked(caseId);

        List<OpenItem> openItems = openItems(caseId);
        if (!openItems.isEmpty() && !request.cancelOpenItems()) {
            throw new CaseHasOpenItemsException(openItems);
        }
        if (!openItems.isEmpty()) {
            jdbc.update("UPDATE case_actions SET status = 'CANCELLED', completed_at = now(), "
                    + "updated_at = now() WHERE case_id = ? AND status = 'OPEN'", caseId);
            jdbc.update("UPDATE case_deadlines SET status = 'CANCELLED', completed_at = now(), "
                    + "updated_at = now() WHERE case_id = ? AND status = 'OPEN'", caseId);
            jdbc.update("UPDATE case_waits SET status = 'CANCELLED', closed_at = now(), "
                    + "updated_at = now() WHERE case_id = ? AND status = 'OPEN'", caseId);
        }
        int updated = jdbc.update("UPDATE cases SET status = 'CLOSED', outcome_assessment = ?, "
                        + "termination_type = ?, outcome_reason = ?, "
                        + "termination_other_explanation = ?, closed_at = now(), closed_by = ?, "
                        + "updated_at = now() WHERE id = ? AND status = 'ACTIVE'",
                request.assessment(), request.terminationType(), reason, otherExplanation,
                access.userId(jwt), caseId);
        if (updated != 1) {
            throw conflict("case_already_closed", "El expediente ya está cerrado");
        }
    }

    private List<OpenItem> openItems(UUID caseId) {
        return jdbc.query("""
                SELECT item_type, id, title, due_at
                FROM (
                    SELECT 'ACTION' AS item_type, id, title, due_at
                    FROM case_actions WHERE case_id = ? AND status = 'OPEN'
                    UNION ALL
                    SELECT 'DEADLINE', id, title, due_at
                    FROM case_deadlines WHERE case_id = ? AND status = 'OPEN'
                    UNION ALL
                    SELECT 'WAIT', id, description, expected_at
                    FROM case_waits WHERE case_id = ? AND status = 'OPEN'
                ) pending
                ORDER BY due_at NULLS LAST, item_type, id
                """, (rs, row) -> new OpenItem(rs.getString("item_type"),
                        rs.getObject("id", UUID.class), rs.getString("title"),
                        instant(rs, "due_at")), caseId, caseId, caseId);
    }

    private void requireActiveCaseLocked(UUID caseId) {
        List<String> statuses = jdbc.queryForList(
                "SELECT status FROM cases WHERE id = ? FOR UPDATE", String.class, caseId);
        if (statuses.isEmpty() || !"ACTIVE".equals(statuses.getFirst())) {
            throw conflict("case_not_active", "El expediente ya no está activo");
        }
    }

    private void requireDocumentBelongsToCase(UUID documentId, UUID caseId) {
        Long count = jdbc.queryForObject(
                "SELECT count(*) FROM documents WHERE id = ? AND case_id = ?",
                Long.class, documentId, caseId);
        require(count != null && count == 1, "invalid_source_document",
                "El documento de origen no pertenece al expediente");
    }

    private void requireActionBelongsToCase(UUID actionId, UUID caseId) {
        Long count = jdbc.queryForObject(
                "SELECT count(*) FROM case_actions WHERE id = ? AND case_id = ?",
                Long.class, actionId, caseId);
        require(count != null && count == 1, "invalid_source_action",
                "La actuación de origen no pertenece al expediente");
    }

    private List<ResponseView> responseViews(UUID caseId, UUID userId) {
        return jdbc.query("""
                SELECT r.id, r.registered_by, r.responded_at, r.channel, r.note,
                       r.undone_at, r.undone_by, r.undo_note,
                       coalesce(array_agg(link.communication_id ORDER BY link.communication_id)
                           FILTER (WHERE link.communication_id IS NOT NULL), ARRAY[]::uuid[]) AS communication_ids
                FROM response_registrations r
                JOIN case_access access ON access.case_id = r.case_id
                LEFT JOIN response_registration_communications link
                  ON link.response_registration_id = r.id
                WHERE r.case_id = ? AND access.user_id = ?
                GROUP BY r.id ORDER BY r.responded_at, r.id
                """, (rs, row) -> {
                    UUID[] ids = (UUID[]) rs.getArray("communication_ids").getArray();
                    return new ResponseView(rs.getObject("id", UUID.class),
                            rs.getObject("registered_by", UUID.class), instant(rs, "responded_at"),
                            rs.getString("channel"), rs.getString("note"), List.of(ids),
                            instant(rs, "undone_at"), rs.getObject("undone_by", UUID.class),
                            rs.getString("undo_note"));
                }, caseId, userId);
    }

    private UUID requireAccessibleItem(String table, UUID itemId, Jwt jwt) {
        if (!Set.of("case_stages", "case_actions", "case_deadlines", "case_waits",
                "response_registrations").contains(table)) {
            throw new IllegalArgumentException("Unsupported tracking table");
        }
        List<UUID> rows = jdbc.queryForList("SELECT item.case_id FROM " + table + " item "
                        + "JOIN case_access access ON access.case_id = item.case_id "
                        + "WHERE item.id = ? AND access.user_id = ?",
                UUID.class, itemId, access.userId(jwt));
        if (rows.isEmpty()) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "tracking_item_not_found",
                    "El elemento no existe o no está disponible");
        }
        return rows.getFirst();
    }

    private AttentionItem attentionRow(ResultSet rs, int row) throws SQLException {
        return new AttentionItem(rs.getString("category"), rs.getObject("case_id", UUID.class),
                rs.getString("reference"), rs.getString("case_title"),
                rs.getObject("item_id", UUID.class), rs.getString("title"),
                instant(rs, "due_at"), instant(rs, "since_at"), rs.getBoolean("verified"),
                rs.getObject("verified_by", UUID.class), instant(rs, "verified_at"));
    }

    private WaitingItem waitingRow(ResultSet rs, int row) throws SQLException {
        return new WaitingItem(rs.getObject("id", UUID.class),
                rs.getObject("case_id", UUID.class), rs.getString("reference"),
                rs.getString("case_title"), rs.getString("waiting_for"),
                rs.getString("description"), instant(rs, "started_at"),
                instant(rs, "expected_at"), rs.getBoolean("overdue"));
    }

    private StageView stageRow(ResultSet rs, int row) throws SQLException {
        return new StageView(rs.getObject("id", UUID.class), rs.getString("stage_type"),
                rs.getString("route"), rs.getString("step"), rs.getString("authority"),
                rs.getString("status"), instant(rs, "started_at"), instant(rs, "ended_at"),
                instant(rs, "review_at"), rs.getString("result"), rs.getString("notes"));
    }

    private ActionView actionRow(ResultSet rs, int row) throws SQLException {
        return new ActionView(rs.getObject("id", UUID.class), rs.getString("title"),
                rs.getString("kind"), rs.getObject("assignee_id", UUID.class),
                instant(rs, "due_at"), rs.getString("status"), instant(rs, "completed_at"),
                rs.getObject("source_document_id", UUID.class), rs.getString("notes"),
                rs.getBoolean("overdue"));
    }

    private DeadlineView deadlineRow(ResultSet rs, int row) throws SQLException {
        Instant verifiedAt = instant(rs, "verified_at");
        return new DeadlineView(rs.getObject("id", UUID.class), rs.getString("title"),
                rs.getString("deadline_type"), instant(rs, "due_at"), rs.getString("source"),
                rs.getString("calculation_explanation"), rs.getString("status"),
                verifiedAt != null, rs.getObject("verified_by", UUID.class), verifiedAt,
                instant(rs, "completed_at"), rs.getObject("source_document_id", UUID.class),
                rs.getBoolean("overdue"));
    }

    private WaitView waitRow(ResultSet rs, int row) throws SQLException {
        return new WaitView(rs.getObject("id", UUID.class), rs.getString("waiting_for"),
                rs.getString("description"), instant(rs, "started_at"),
                instant(rs, "expected_at"), rs.getString("status"), instant(rs, "closed_at"),
                rs.getObject("source_action_id", UUID.class), rs.getString("notes"),
                rs.getBoolean("overdue"));
    }

    private Instant instant(ResultSet rs, String column) throws SQLException {
        Timestamp value = rs.getTimestamp(column);
        return value == null ? null : value.toInstant();
    }

    private Timestamp timestamp(Instant value) {
        return value == null ? null : Timestamp.from(value);
    }

    private String requiredText(String value, String field) {
        require(value != null && !value.isBlank(), "missing_" + field,
                "Falta un campo obligatorio");
        return value.trim();
    }

    private void require(boolean condition, String code, String message) {
        if (!condition) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, code, message);
        }
    }

    private DocumentApiException conflict(String code, String message) {
        return new DocumentApiException(HttpStatus.CONFLICT, code, message);
    }
}
