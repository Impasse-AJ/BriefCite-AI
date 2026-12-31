package com.briefcite.api;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.core.io.PathResource;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
public class DocumentController {
    private static final Pattern CASE_REFERENCE = Pattern.compile("BC-[A-Z0-9]{4}-[0-9]{3}");
    private final DocumentStorageService storage;
    private final CommunicationService communications;
    private final CaseAccessService access;
    private final JdbcTemplate jdbc;

    public DocumentController(DocumentStorageService storage, CommunicationService communications,
            CaseAccessService access, JdbcTemplate jdbc) {
        this.storage = storage;
        this.communications = communications;
        this.access = access;
        this.jdbc = jdbc;
    }

    public record EmailIngestionJson(String caseReference, String originalFilename,
            String contentBase64, String sender, String subject, String messageId, String receivedAt) {
        @Override
        public String toString() {
            return "EmailIngestionJson[contentBase64=redacted]";
        }
    }

    public record EmailCommunicationJson(String caseReference, String sender, String subject,
            String messageId, String receivedAt) {}

    @PostMapping(path = "/api/cases/{caseId}/documents", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<DocumentView> upload(@PathVariable UUID caseId,
            @RequestParam("file") MultipartFile file, @AuthenticationPrincipal Jwt jwt) {
        access.requireCase(caseId, jwt);
        return created(storage.store(caseId, file, DocumentStorageService.Source.PORTAL, null));
    }

    @GetMapping("/api/documents/{id}")
    public DocumentView metadata(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        DocumentView document = storage.requireMetadata(id);
        access.requireCase(document.caseId(), jwt);
        return document;
    }

    @GetMapping("/api/documents/{id}/download")
    public ResponseEntity<Resource> download(@PathVariable UUID id, @AuthenticationPrincipal Jwt jwt) {
        DocumentStorageService.Download download = storage.requireDownload(id);
        access.requireCase(download.metadata().caseId(), jwt);
        ContentDisposition disposition = ContentDisposition.attachment()
                .filename(download.metadata().originalFilename(), StandardCharsets.UTF_8).build();
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .contentLength(download.metadata().fileSize())
                .cacheControl(CacheControl.noStore())
                .header(HttpHeaders.CONTENT_DISPOSITION, disposition.toString())
                .body(new PathResource(download.path()));
    }

    @PostMapping(path = "/api/internal/email-ingestion", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<DocumentView> emailIngestion(
            @RequestParam String caseReference,
            @RequestParam("file") MultipartFile file,
            @RequestParam String sender,
            @RequestParam(required = false) String subject,
            @RequestParam String messageId,
            @RequestParam String receivedAt) {
        UUID caseId = requireCase(caseReference);
        var email = emailMetadata(sender, subject, messageId, receivedAt);
        return created(storage.store(caseId, file, DocumentStorageService.Source.EMAIL, email));
    }

    @PostMapping(path = "/api/internal/email-ingestion", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<DocumentView> emailIngestionJson(@RequestBody EmailIngestionJson request) {
        if (request == null) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_json",
                    "Debe enviar los datos del documento");
        }
        UUID caseId = requireCase(request.caseReference());
        var email = emailMetadata(request.sender(), request.subject(), request.messageId(),
                request.receivedAt());
        return created(storage.storeBase64(caseId, request.originalFilename(), request.contentBase64(),
                DocumentStorageService.Source.EMAIL, email));
    }

    @PostMapping(path = "/api/internal/email-communications",
            consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<CommunicationService.CommunicationView> emailCommunication(
            @RequestBody EmailCommunicationJson request) {
        if (request == null) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_json",
                    "Debe enviar los datos de la comunicación");
        }
        UUID caseId = requireCase(request.caseReference());
        var email = emailMetadata(request.sender(), request.subject(), request.messageId(),
                request.receivedAt());
        var communication = communications.upsertInboundEmail(caseId, email);
        return ResponseEntity.created(URI.create("/api/communications/" + communication.id()))
                .body(communication);
    }

    private UUID requireCase(String caseReference) {
        if (caseReference == null || !CASE_REFERENCE.matcher(caseReference).matches()) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_case_reference",
                    "La referencia debe tener el formato BC-XXXX-NNN");
        }
        List<UUID> cases = jdbc.queryForList(
                "SELECT id FROM cases WHERE reference = ?", UUID.class, caseReference);
        if (cases.isEmpty()) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "case_not_found",
                    "No existe un expediente con esa referencia; no se ha creado ninguno");
        }
        return cases.getFirst();
    }

    private DocumentStorageService.EmailMetadata emailMetadata(String sender, String subject,
            String messageId, String receivedAt) {
        Instant received;
        try {
            received = Instant.parse(receivedAt);
        } catch (DateTimeParseException | NullPointerException exception) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_received_at",
                    "receivedAt debe ser una fecha ISO-8601 en UTC");
        }
        return new DocumentStorageService.EmailMetadata(sender, subject, messageId, received);
    }

    private ResponseEntity<DocumentView> created(DocumentView document) {
        return ResponseEntity.created(URI.create("/api/documents/" + document.id())).body(document);
    }
}
