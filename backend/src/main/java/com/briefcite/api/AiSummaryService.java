package com.briefcite.api;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AiSummaryService {
    private final JdbcTemplate jdbc;
    private final CaseAccessService access;
    private final ObjectMapper json;
    private final String provider;
    private final String requestedModel;
    private final int maxAttempts;

    public AiSummaryService(JdbcTemplate jdbc, CaseAccessService access, ObjectMapper json,
            @Value("${AI_PROVIDER:mock}") String provider,
            @Value("${AI_MODEL:claude-opus-5-5}") String configuredModel,
            @Value("${AI_SUMMARY_MAX_ATTEMPTS:1}") int maxAttempts) {
        this.jdbc = jdbc;
        this.access = access;
        this.json = json;
        this.provider = provider.strip().toLowerCase(Locale.ROOT);
        if (!this.provider.equals("mock") && !this.provider.equals("anthropic")) {
            throw new IllegalArgumentException("AI_PROVIDER debe ser mock o anthropic");
        }
        if (maxAttempts < 1) {
            throw new IllegalArgumentException("AI_SUMMARY_MAX_ATTEMPTS debe ser mayor que cero");
        }
        this.requestedModel = this.provider.equals("mock") ? "mock-v2" : configuredModel.strip();
        if (this.requestedModel.isEmpty()) {
            throw new IllegalArgumentException("AI_MODEL no puede estar vacío");
        }
        this.maxAttempts = maxAttempts;
    }

    @Transactional
    public SummaryView request(UUID caseId, Jwt jwt) {
        access.requireCase(caseId, jwt);
        jdbc.queryForObject("SELECT id FROM cases WHERE id = ? FOR UPDATE", UUID.class, caseId);
        Integer active = jdbc.queryForObject("SELECT count(*) FROM ai_summaries "
                + "WHERE case_id = ? AND status IN ('PENDING', 'PROCESSING')", Integer.class, caseId);
        if (active != null && active > 0) {
            throw new DocumentApiException(HttpStatus.CONFLICT, "summary_already_running",
                    "Ya hay un resumen en proceso para este expediente");
        }

        Integer version = jdbc.queryForObject(
                "SELECT COALESCE(max(version), 0) + 1 FROM ai_summaries WHERE case_id = ?",
                Integer.class, caseId);
        String fingerprint = fingerprint(caseId);
        UUID id = jdbc.queryForObject("INSERT INTO ai_summaries "
                        + "(case_id, version, status, provider, requested_model, requested_by, "
                        + "input_fingerprint, max_attempts) "
                        + "VALUES (?, ?, 'PENDING', ?, ?, ?, ?, ?) RETURNING id",
                UUID.class, caseId, version, provider, requestedModel, access.userId(jwt),
                fingerprint, maxAttempts);
        return getAccessible(caseId, id, jwt);
    }

    public SummaryView latest(UUID caseId, Jwt jwt) {
        access.requireCase(caseId, jwt);
        List<SummaryView> rows = jdbc.query(summarySelect()
                        + " WHERE s.case_id = ? ORDER BY s.version DESC LIMIT 1",
                this::mapSummary, caseId);
        if (rows.isEmpty()) {
            throw notFound();
        }
        return withStaleness(rows.getFirst(), caseId);
    }

    public SummaryView get(UUID caseId, UUID summaryId, Jwt jwt) {
        return getAccessible(caseId, summaryId, jwt);
    }

    public List<SummaryView> history(UUID caseId, Jwt jwt) {
        access.requireCase(caseId, jwt);
        String current = fingerprint(caseId);
        return jdbc.query(summarySelect() + " WHERE s.case_id = ? ORDER BY s.version DESC",
                        this::mapSummary, caseId).stream()
                .map(item -> item.withStale(isStale(item, current)))
                .toList();
    }

    private SummaryView getAccessible(UUID caseId, UUID summaryId, Jwt jwt) {
        access.requireCase(caseId, jwt);
        List<SummaryView> rows = jdbc.query(summarySelect()
                        + " WHERE s.id = ? AND s.case_id = ?",
                this::mapSummary, summaryId, caseId);
        if (rows.isEmpty()) {
            throw notFound();
        }
        return withStaleness(rows.getFirst(), caseId);
    }

    private SummaryView withStaleness(SummaryView summary, UUID caseId) {
        return summary.withStale(isStale(summary, fingerprint(caseId)));
    }

    private boolean isStale(SummaryView summary, String current) {
        return summary.status().equals("COMPLETED") && !summary.inputFingerprint().equals(current);
    }

    private String fingerprint(UUID caseId) {
        String payload = jdbc.queryForObject(
                "SELECT ai_case_input_payload(?)::text", String.class, caseId);
        if (payload == null) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "case_not_found",
                    "El expediente no existe o no está disponible");
        }
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(payload.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 no está disponible", exception);
        }
    }

    private String summarySelect() {
        return "SELECT s.id, s.case_id, s.version, s.status, s.provider, s.requested_model, "
                + "s.served_model, s.requested_by, s.requested_at, s.processing_started_at, "
                + "s.completed_at, s.attempts, s.max_attempts, s.input_fingerprint, "
                + "s.sections_config_version, s.content::text AS content, "
                + "s.citations::text AS citations, s.input_tokens, s.output_tokens, "
                + "s.provider_stop_reason, s.provider_request_id, "
                + "s.error_code, s.error_message FROM ai_summaries s";
    }

    private SummaryView mapSummary(ResultSet result, int row) throws SQLException {
        return new SummaryView(
                result.getObject("id", UUID.class),
                result.getObject("case_id", UUID.class),
                result.getInt("version"),
                result.getString("status"),
                result.getString("provider"),
                result.getString("requested_model"),
                result.getString("served_model"),
                result.getObject("requested_by", UUID.class),
                instant(result, "requested_at"),
                instant(result, "processing_started_at"),
                instant(result, "completed_at"),
                result.getInt("attempts"),
                result.getInt("max_attempts"),
                result.getString("input_fingerprint"),
                result.getString("sections_config_version"),
                parseJson(result.getString("content")),
                parseJson(result.getString("citations")),
                nullableInteger(result, "input_tokens"),
                nullableInteger(result, "output_tokens"),
                result.getString("provider_stop_reason"),
                result.getString("provider_request_id"),
                result.getString("error_code"),
                result.getString("error_message"),
                false);
    }

    private JsonNode parseJson(String value) throws SQLException {
        if (value == null) {
            return null;
        }
        try {
            return json.readTree(value);
        } catch (JsonProcessingException exception) {
            throw new SQLException("JSON persistido no válido", exception);
        }
    }

    private Instant instant(ResultSet result, String column) throws SQLException {
        Timestamp value = result.getTimestamp(column);
        return value == null ? null : value.toInstant();
    }

    private Integer nullableInteger(ResultSet result, String column) throws SQLException {
        int value = result.getInt(column);
        return result.wasNull() ? null : value;
    }

    private DocumentApiException notFound() {
        return new DocumentApiException(HttpStatus.NOT_FOUND, "summary_not_found",
                "El resumen no existe o no está disponible");
    }

    public record SummaryView(UUID id, UUID caseId, int version, String status, String provider,
            String requestedModel, String servedModel, UUID requestedBy, Instant requestedAt,
            Instant processingStartedAt, Instant completedAt, int attempts, int maxAttempts,
            String inputFingerprint, String sectionsConfigVersion, JsonNode content,
            JsonNode citations, Integer inputTokens, Integer outputTokens,
            String providerStopReason, String providerRequestId, String errorCode,
            String errorMessage, boolean stale) {
        SummaryView withStale(boolean newStale) {
            return new SummaryView(id, caseId, version, status, provider, requestedModel,
                    servedModel, requestedBy, requestedAt, processingStartedAt, completedAt,
                    attempts, maxAttempts, inputFingerprint, sectionsConfigVersion, content,
                    citations, inputTokens, outputTokens, providerStopReason, providerRequestId,
                    errorCode, errorMessage, newStale);
        }
    }
}
