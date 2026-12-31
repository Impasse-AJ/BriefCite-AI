package com.briefcite.api;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class ReadController {
    private final JdbcTemplate jdbc;
    private final CaseAccessService access;

    public ReadController(JdbcTemplate jdbc, CaseAccessService access) {
        this.jdbc = jdbc;
        this.access = access;
    }

    public record ClientView(UUID id, String reference, String firstName, String lastName,
            String email, String phone, Instant createdAt, Instant updatedAt) {}

    public record CaseView(UUID id, String reference, UUID clientId, String title,
            String caseType, String status, String description, String outcomeAssessment,
            String terminationType, String outcomeReason, String terminationOtherExplanation,
            Instant closedAt, UUID closedBy, Instant createdAt, Instant updatedAt) {}

    @GetMapping("/api/clients")
    public List<ClientView> clients(@AuthenticationPrincipal Jwt jwt) {
        return jdbc.query("SELECT DISTINCT c.* FROM clients c JOIN cases x ON x.client_id = c.id "
                        + "JOIN case_access a ON a.case_id = x.id WHERE a.user_id = ? ORDER BY c.reference",
                this::clientRow, access.userId(jwt));
    }

    @GetMapping("/api/clients/{id}")
    public ClientView client(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        return one(jdbc.query("SELECT DISTINCT c.* FROM clients c JOIN cases x ON x.client_id = c.id "
                        + "JOIN case_access a ON a.case_id = x.id WHERE c.id = ? AND a.user_id = ?",
                this::clientRow, id, access.userId(jwt)));
    }

    @GetMapping("/api/cases")
    public List<CaseView> cases(@AuthenticationPrincipal Jwt jwt) {
        return jdbc.query("SELECT x.* FROM cases x JOIN case_access a ON a.case_id = x.id "
                        + "WHERE a.user_id = ? ORDER BY x.created_at DESC, x.reference",
                this::caseRow, access.userId(jwt));
    }

    @GetMapping("/api/cases/{id}")
    public CaseView caseById(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        access.requireCase(id, jwt);
        return one(jdbc.query("SELECT * FROM cases WHERE id = ?", this::caseRow, id));
    }

    @GetMapping("/api/cases/{caseId}/documents")
    public List<DocumentView> documents(@PathVariable UUID caseId, @AuthenticationPrincipal Jwt jwt) {
        access.requireCase(caseId, jwt);
        return jdbc.query("SELECT id, case_id, original_filename, mime_type, file_size, source, "
                        + "status, page_count, ocr_used, created_at, processed_at, email_sender, "
                        + "email_subject, email_message_id, email_received_at, processing_started_at, "
                        + "processing_error "
                        + "FROM documents WHERE case_id = ? ORDER BY created_at, id",
                this::document, caseId);
    }

    private ClientView clientRow(ResultSet rs, int rowNum) throws SQLException {
        return new ClientView(rs.getObject("id", UUID.class), rs.getString("reference"),
                rs.getString("first_name"), rs.getString("last_name"), rs.getString("email"),
                rs.getString("phone"), rs.getTimestamp("created_at").toInstant(),
                rs.getTimestamp("updated_at").toInstant());
    }

    private CaseView caseRow(ResultSet rs, int rowNum) throws SQLException {
        return new CaseView(rs.getObject("id", UUID.class), rs.getString("reference"),
                rs.getObject("client_id", UUID.class), rs.getString("title"),
                rs.getString("case_type"), rs.getString("status"), rs.getString("description"),
                rs.getString("outcome_assessment"), rs.getString("termination_type"),
                rs.getString("outcome_reason"),
                rs.getString("termination_other_explanation"),
                rs.getTimestamp("closed_at") == null ? null
                        : rs.getTimestamp("closed_at").toInstant(),
                rs.getObject("closed_by", UUID.class),
                rs.getTimestamp("created_at").toInstant(),
                rs.getTimestamp("updated_at").toInstant());
    }

    private DocumentView document(ResultSet rs, int rowNum) throws SQLException {
        var processedAt = rs.getTimestamp("processed_at");
        var processingStartedAt = rs.getTimestamp("processing_started_at");
        var emailReceivedAt = rs.getTimestamp("email_received_at");
        Integer pageCount = (Integer) rs.getObject("page_count");
        return new DocumentView(rs.getObject("id", UUID.class), rs.getObject("case_id", UUID.class),
                rs.getString("original_filename"), rs.getString("mime_type"), rs.getLong("file_size"),
                rs.getString("source"), rs.getString("status"),
                pageCount, rs.getBoolean("ocr_used"), rs.getTimestamp("created_at").toInstant(),
                processedAt == null ? null : processedAt.toInstant(),
                processingStartedAt == null ? null : processingStartedAt.toInstant(),
                rs.getString("processing_error"), rs.getString("email_sender"),
                rs.getString("email_subject"), rs.getString("email_message_id"),
                emailReceivedAt == null ? null : emailReceivedAt.toInstant());
    }

    private <T> T one(List<T> rows) {
        if (rows.isEmpty()) {
            throw new DocumentApiException(org.springframework.http.HttpStatus.NOT_FOUND, "not_found",
                    "El recurso no existe o no está disponible");
        }
        return rows.getFirst();
    }
}
