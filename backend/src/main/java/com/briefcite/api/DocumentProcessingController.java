package com.briefcite.api;

import java.math.BigDecimal;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class DocumentProcessingController {
    private static final String PAGE_SEPARATOR = "\n\f\n";
    private final JdbcTemplate jdbc;
    private final CaseAccessService access;
    private final DocumentStorageService storage;

    public DocumentProcessingController(JdbcTemplate jdbc, CaseAccessService access,
            DocumentStorageService storage) {
        this.jdbc = jdbc;
        this.access = access;
        this.storage = storage;
    }

    public record PageView(UUID id, int pageNumber, BigDecimal widthPt, BigDecimal heightPt,
            int charCount, boolean hasTextLayer, boolean requiresOcr,
            String ocrReason, BigDecimal imageAreaRatio, String text, String ocrStatus, int ocrAttempts,
            String ocrError, String ocrEngine, String ocrEngineVersion, String ocrRenderer,
            String ocrRendererVersion, Integer ocrRenderDpi, String ocrLanguage,
            BigDecimal ocrConfidence, Instant ocrProcessedAt) {}

    public record TextBlockView(int blockIndex, String text, BigDecimal xMin, BigDecimal yMin,
            BigDecimal xMax, BigDecimal yMax, String extractionMethod,
            BigDecimal confidence, boolean verified) {}

    public record DocumentTextView(UUID documentId, int pageCount, String text) {}

    @GetMapping("/api/documents/{id}/pages")
    public List<PageView> pages(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        requireDocumentAccess(id, jwt);
        return jdbc.query("SELECT id, page_number, width_pt, height_pt, char_count, "
                        + "has_text_layer, requires_ocr, ocr_reason, image_area_ratio, text, ocr_status, "
                        + "ocr_attempts, ocr_error, ocr_engine, ocr_engine_version, ocr_renderer, "
                        + "ocr_renderer_version, ocr_render_dpi, ocr_language, ocr_confidence, "
                        + "ocr_processed_at "
                        + "FROM document_pages WHERE document_id = ? ORDER BY page_number",
                this::pageRow, id);
    }

    @GetMapping("/api/documents/{id}/pages/{pageNumber}/blocks")
    public List<TextBlockView> blocks(@PathVariable UUID id, @PathVariable int pageNumber,
            @AuthenticationPrincipal Jwt jwt) {
        requireDocumentAccess(id, jwt);
        List<UUID> pages = jdbc.queryForList(
                "SELECT id FROM document_pages WHERE document_id = ? AND page_number = ?",
                UUID.class, id, pageNumber);
        if (pages.isEmpty()) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "document_page_not_found",
                    "La página del documento no existe");
        }
        return jdbc.query("SELECT block_index, text, x_min, y_min, x_max, y_max, "
                        + "extraction_method, confidence, verified FROM document_text_blocks "
                        + "WHERE page_id = ? ORDER BY extraction_method, block_index",
                this::blockRow, pages.getFirst());
    }

    @GetMapping("/api/documents/{id}/text")
    public DocumentTextView text(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        requireDocumentAccess(id, jwt);
        List<String> pages = jdbc.queryForList(
                "SELECT text FROM document_pages WHERE document_id = ? ORDER BY page_number",
                String.class, id);
        return new DocumentTextView(id, pages.size(), String.join(PAGE_SEPARATOR, pages));
    }

    @PostMapping("/api/documents/{id}/reprocess")
    @Transactional
    public DocumentView reprocess(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        DocumentView document = requireDocumentAccess(id, jwt);
        if (!access.isAdmin(jwt)) {
            throw new DocumentApiException(HttpStatus.FORBIDDEN, "admin_required",
                    "Solo un administrador puede reprocesar documentos");
        }
        int updated = jdbc.update("UPDATE documents SET status = 'RECEIVED', page_count = NULL, "
                        + "ocr_used = false, processed_at = NULL, processing_started_at = NULL, "
                        + "processing_error = NULL WHERE id = ? AND status <> 'PROCESSING'",
                document.id());
        if (updated == 0) {
            throw new DocumentApiException(HttpStatus.CONFLICT, "document_processing",
                    "El documento ya se está procesando");
        }
        return storage.requireMetadata(id);
    }

    private DocumentView requireDocumentAccess(UUID documentId, Jwt jwt) {
        DocumentView document = storage.requireMetadata(documentId);
        access.requireCase(document.caseId(), jwt);
        return document;
    }

    private PageView pageRow(ResultSet rs, int rowNumber) throws SQLException {
        var ocrProcessedAt = rs.getTimestamp("ocr_processed_at");
        return new PageView(rs.getObject("id", UUID.class), rs.getInt("page_number"),
                rs.getBigDecimal("width_pt"), rs.getBigDecimal("height_pt"),
                rs.getInt("char_count"), rs.getBoolean("has_text_layer"),
                rs.getBoolean("requires_ocr"), rs.getString("ocr_reason"),
                rs.getBigDecimal("image_area_ratio"),
                rs.getString("text"), rs.getString("ocr_status"), rs.getInt("ocr_attempts"),
                rs.getString("ocr_error"), rs.getString("ocr_engine"),
                rs.getString("ocr_engine_version"), rs.getString("ocr_renderer"),
                rs.getString("ocr_renderer_version"), (Integer) rs.getObject("ocr_render_dpi"),
                rs.getString("ocr_language"), rs.getBigDecimal("ocr_confidence"),
                ocrProcessedAt == null ? null : ocrProcessedAt.toInstant());
    }

    private TextBlockView blockRow(ResultSet rs, int rowNumber) throws SQLException {
        return new TextBlockView(rs.getInt("block_index"), rs.getString("text"),
                rs.getBigDecimal("x_min"), rs.getBigDecimal("y_min"),
                rs.getBigDecimal("x_max"), rs.getBigDecimal("y_max"),
                rs.getString("extraction_method"), rs.getBigDecimal("confidence"),
                rs.getBoolean("verified"));
    }
}
