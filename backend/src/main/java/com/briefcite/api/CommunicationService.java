package com.briefcite.api;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CommunicationService {
    private final JdbcTemplate jdbc;

    public CommunicationService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record CommunicationView(UUID id, UUID caseId, String direction, String channel,
            String counterpartyType, Instant occurredAt, String sender, String recipients,
            String subject, String summary, String providerMessageId, UUID inReplyToId,
            Instant createdAt) {}

    @Transactional
    public CommunicationView upsertInboundEmail(UUID caseId,
            DocumentStorageService.EmailMetadata metadata) {
        validateEmail(metadata);
        List<CommunicationView> rows = jdbc.query(
                "INSERT INTO communications (case_id, direction, channel, counterparty_type, "
                        + "occurred_at, sender, subject, provider_message_id) "
                        + "VALUES (?, 'INBOUND', 'EMAIL', 'CLIENT', ?, ?, ?, ?) "
                        + "ON CONFLICT (case_id, provider_message_id) DO UPDATE "
                        + "SET provider_message_id = EXCLUDED.provider_message_id "
                        + "RETURNING id, case_id, direction, channel, counterparty_type, occurred_at, "
                        + "sender, recipients, subject, summary, provider_message_id, in_reply_to_id, "
                        + "created_at",
                this::row, caseId, Timestamp.from(metadata.receivedAt()), metadata.sender(),
                metadata.subject(), metadata.messageId());
        return rows.getFirst();
    }

    public List<CommunicationView> forCase(UUID caseId, UUID userId) {
        return jdbc.query("SELECT c.id, c.case_id, c.direction, c.channel, c.counterparty_type, "
                        + "c.occurred_at, c.sender, c.recipients, c.subject, c.summary, "
                        + "c.provider_message_id, c.in_reply_to_id, c.created_at "
                        + "FROM communications c JOIN case_access a ON a.case_id = c.case_id "
                        + "WHERE c.case_id = ? AND a.user_id = ? ORDER BY c.occurred_at, c.id",
                this::row, caseId, userId);
    }

    private void validateEmail(DocumentStorageService.EmailMetadata metadata) {
        if (metadata == null || metadata.receivedAt() == null
                || blank(metadata.sender()) || blank(metadata.messageId())
                || metadata.sender().length() > 320 || metadata.messageId().length() > 998
                || (metadata.subject() != null && metadata.subject().length() > 998)) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_email_metadata",
                    "Faltan metadatos obligatorios del correo o superan la longitud permitida");
        }
    }

    private boolean blank(String value) {
        return value == null || value.isBlank();
    }

    private CommunicationView row(ResultSet rs, int rowNumber) throws SQLException {
        var reply = rs.getObject("in_reply_to_id", UUID.class);
        return new CommunicationView(rs.getObject("id", UUID.class),
                rs.getObject("case_id", UUID.class), rs.getString("direction"),
                rs.getString("channel"), rs.getString("counterparty_type"),
                rs.getTimestamp("occurred_at").toInstant(), rs.getString("sender"),
                rs.getString("recipients"), rs.getString("subject"), rs.getString("summary"),
                rs.getString("provider_message_id"), reply,
                rs.getTimestamp("created_at").toInstant());
    }
}
