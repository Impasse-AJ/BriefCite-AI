package com.briefcite.api;

import jakarta.annotation.PostConstruct;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.util.unit.DataSize;
import org.springframework.web.multipart.MultipartFile;

@Service
public class DocumentStorageService {
    private static final String VIEW_COLUMNS = "id, case_id, original_filename, mime_type, file_size, "
            + "source, status, page_count, ocr_used, created_at, processed_at, email_sender, "
            + "email_subject, email_message_id, email_received_at, processing_started_at, "
            + "processing_error";
    private final JdbcTemplate jdbc;
    private final CommunicationService communications;
    private final Path root;
    private final long maximumBytes;

    public enum Source { EMAIL, PORTAL, MANUAL, API }

    public record EmailMetadata(String sender, String subject, String messageId, Instant receivedAt) {}
    public record Download(DocumentView metadata, Path path) {}

    public DocumentStorageService(JdbcTemplate jdbc, CommunicationService communications,
            @Value("${documents.root}") String documentsRoot,
            @Value("${documents.max-size}") DataSize maximumSize,
            @Value("${spring.servlet.multipart.max-request-size}") DataSize maximumRequestSize) {
        this.jdbc = jdbc;
        this.communications = communications;
        this.root = Path.of(documentsRoot).toAbsolutePath().normalize();
        this.maximumBytes = maximumSize.toBytes();
        if (maximumBytes <= 0) {
            throw new IllegalArgumentException("DOCUMENT_MAX_SIZE must be greater than zero");
        }
        if (maximumRequestSize.toBytes() <= maximumBytes) {
            throw new IllegalArgumentException(
                    "DOCUMENT_MAX_REQUEST_SIZE must be greater than DOCUMENT_MAX_SIZE");
        }
    }

    @PostConstruct
    void verifyStorage() throws IOException {
        Files.createDirectories(root.resolve("originals"));
        Path temporaryDirectory = root.resolve(".tmp");
        Files.createDirectories(temporaryDirectory);
        Path probe = Files.createTempFile(temporaryDirectory, "write-probe-", ".tmp");
        Files.delete(probe);
    }

    @Transactional
    public DocumentView store(UUID caseId, MultipartFile upload, Source source,
            EmailMetadata emailMetadata) {
        if (upload == null) {
            throw emptyFile();
        }
        return store(caseId, upload.getOriginalFilename(), upload.getSize(), upload::getInputStream,
                source, emailMetadata);
    }

    @Transactional
    public DocumentView storeBase64(UUID caseId, String originalFilename, String contentBase64,
            Source source, EmailMetadata emailMetadata) {
        if (contentBase64 == null || contentBase64.isBlank()) {
            throw emptyFile();
        }
        long maximumBase64Length = ((maximumBytes + 2) / 3) * 4;
        if (contentBase64.length() > maximumBase64Length) {
            throw tooLarge();
        }
        byte[] content;
        try {
            content = Base64.getDecoder().decode(contentBase64);
        } catch (IllegalArgumentException exception) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_base64",
                    "El contenido del documento no es base64 válido");
        }
        return store(caseId, originalFilename, content.length,
                () -> new ByteArrayInputStream(content), source, emailMetadata);
    }

    private DocumentView store(UUID caseId, String suppliedFilename, long suppliedSize,
            ContentSource content, Source source, EmailMetadata emailMetadata) {
        String originalFilename = validateRequest(suppliedFilename, suppliedSize, source, emailMetadata);
        UUID documentId = UUID.randomUUID();
        Path temporary = root.resolve(".tmp").resolve(documentId + ".upload");
        Path finalPath = null;
        boolean databaseRowCreated = false;
        try {
            StoredFile stored = copyOriginal(content, temporary);
            if (!isPdf(temporary, stored.size())) {
                throw new DocumentApiException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "invalid_pdf",
                        "El fichero no contiene un PDF válido");
            }
            if (duplicateExists(caseId, stored.sha256())) {
                throw duplicate();
            }
            UUID communicationId = emailMetadata == null ? null
                    : communications.upsertInboundEmail(caseId, emailMetadata).id();

            Path relative = Path.of("originals", caseId.toString(), documentId + ".pdf");
            finalPath = safePath(relative);
            Files.createDirectories(finalPath.getParent());
            moveWithoutOverwrite(temporary, finalPath);
            deleteFileIfTransactionRollsBack(finalPath);

            int inserted = jdbc.update("INSERT INTO documents (id, case_id, original_filename, stored_filename, "
                            + "mime_type, file_size, sha256, storage_path, source, status, "
                            + "email_sender, email_subject, email_message_id, email_received_at, "
                            + "communication_id) "
                            + "VALUES (?, ?, ?, ?, 'application/pdf', ?, ?, ?, ?, 'RECEIVED', "
                            + "?, ?, ?, ?, ?) "
                            + "ON CONFLICT (case_id, sha256) DO NOTHING",
                    documentId, caseId, originalFilename, documentId + ".pdf", stored.size(),
                    stored.sha256(), relative.toString().replace('\\', '/'), source.name(),
                    emailMetadata == null ? null : emailMetadata.sender(),
                    emailMetadata == null ? null : emailMetadata.subject(),
                    emailMetadata == null ? null : emailMetadata.messageId(),
                    emailMetadata == null ? null : Timestamp.from(emailMetadata.receivedAt()),
                    communicationId);
            if (inserted == 0) {
                throw duplicate();
            }
            databaseRowCreated = true;
            return requireMetadata(documentId);
        } catch (DocumentApiException exception) {
            deleteQuietly(temporary);
            if (!databaseRowCreated) {
                deleteQuietly(finalPath);
            }
            throw exception;
        } catch (IOException exception) {
            deleteQuietly(temporary);
            if (!databaseRowCreated) {
                deleteQuietly(finalPath);
            }
            throw new DocumentApiException(HttpStatus.INTERNAL_SERVER_ERROR, "storage_error",
                    "No se pudo almacenar el documento");
        } catch (RuntimeException exception) {
            deleteQuietly(temporary);
            if (!databaseRowCreated) {
                deleteQuietly(finalPath);
            }
            throw exception;
        } finally {
            deleteQuietly(temporary);
        }
    }

    public DocumentView requireMetadata(UUID documentId) {
        List<DocumentView> rows = jdbc.query(
                "SELECT " + VIEW_COLUMNS + " FROM documents WHERE id = ?", this::documentRow, documentId);
        if (rows.isEmpty()) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "document_not_found",
                    "El documento no existe");
        }
        return rows.getFirst();
    }

    public Download requireDownload(UUID documentId) {
        record StoredDocument(DocumentView view, String storedFilename, String storagePath) {}
        List<StoredDocument> rows = jdbc.query(
                "SELECT " + VIEW_COLUMNS + ", stored_filename, storage_path FROM documents WHERE id = ?",
                (rs, row) -> new StoredDocument(documentRow(rs, row), rs.getString("stored_filename"),
                        rs.getString("storage_path")), documentId);
        if (rows.isEmpty()) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "document_not_found",
                    "El documento no existe");
        }
        StoredDocument stored = rows.getFirst();
        Path expectedRelative = Path.of("originals", stored.view().caseId().toString(),
                stored.view().id() + ".pdf");
        String expectedStorage = expectedRelative.toString().replace('\\', '/');
        if (!stored.storedFilename().equals(stored.view().id() + ".pdf")
                || !stored.storagePath().equals(expectedStorage)) {
            throw new DocumentApiException(HttpStatus.INTERNAL_SERVER_ERROR, "invalid_storage_path",
                    "La ruta interna del documento no es válida");
        }
        Path path = safePath(expectedRelative);
        if (!Files.isRegularFile(path) || Files.isSymbolicLink(path)) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "document_file_missing",
                    "El fichero del documento no está disponible");
        }
        return new Download(stored.view(), path);
    }

    private String validateRequest(String suppliedFilename, long suppliedSize, Source source,
            EmailMetadata emailMetadata) {
        if (suppliedSize <= 0) {
            throw emptyFile();
        }
        if (suppliedSize > maximumBytes) {
            throw tooLarge();
        }
        String filename = suppliedFilename;
        if (filename == null || filename.isBlank() || filename.length() > 255
                || filename.chars().anyMatch(character -> character < 32)) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_filename",
                    "El nombre original del fichero no es válido");
        }
        if (source == Source.EMAIL && (emailMetadata == null || emailMetadata.sender() == null
                || emailMetadata.sender().isBlank() || emailMetadata.messageId() == null
                || emailMetadata.messageId().isBlank() || emailMetadata.receivedAt() == null)) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_email_metadata",
                    "Faltan metadatos obligatorios del correo");
        }
        if (emailMetadata != null && (emailMetadata.sender().length() > 320
                || emailMetadata.messageId().length() > 998
                || (emailMetadata.subject() != null && emailMetadata.subject().length() > 998))) {
            throw new DocumentApiException(HttpStatus.BAD_REQUEST, "invalid_email_metadata",
                    "Los metadatos del correo superan la longitud permitida");
        }
        if (source != Source.EMAIL && emailMetadata != null) {
            throw new IllegalArgumentException("Email metadata is only valid for EMAIL documents");
        }
        return filename;
    }

    private StoredFile copyOriginal(ContentSource content, Path temporary) throws IOException {
        MessageDigest digest = sha256Digest();
        long size = 0;
        try (InputStream input = content.open();
                OutputStream output = Files.newOutputStream(temporary, StandardOpenOption.CREATE_NEW,
                        StandardOpenOption.WRITE)) {
            byte[] buffer = new byte[8192];
            int read;
            while ((read = input.read(buffer)) != -1) {
                size += read;
                if (size > maximumBytes) {
                    throw tooLarge();
                }
                digest.update(buffer, 0, read);
                output.write(buffer, 0, read);
            }
        }
        return new StoredFile(size, HexFormat.of().formatHex(digest.digest()));
    }

    private boolean isPdf(Path path, long size) throws IOException {
        if (size < 12) {
            return false;
        }
        byte[] header = new byte[8];
        try (InputStream input = Files.newInputStream(path)) {
            if (input.read(header) != header.length) {
                return false;
            }
        }
        String signature = new String(header, StandardCharsets.US_ASCII);
        if (!signature.matches("%PDF-[12]\\.[0-9]")) {
            return false;
        }
        int tailSize = (int) Math.min(size, 2048);
        byte[] tail = new byte[tailSize];
        try (var channel = Files.newByteChannel(path, StandardOpenOption.READ)) {
            channel.position(size - tailSize);
            java.nio.ByteBuffer buffer = java.nio.ByteBuffer.wrap(tail);
            while (buffer.hasRemaining() && channel.read(buffer) != -1) {
                // Read the complete tail.
            }
        }
        return new String(tail, StandardCharsets.ISO_8859_1).contains("%%EOF");
    }

    private boolean duplicateExists(UUID caseId, String sha256) {
        Long count = jdbc.queryForObject(
                "SELECT count(*) FROM documents WHERE case_id = ? AND sha256 = ?",
                Long.class, caseId, sha256);
        return count != null && count > 0;
    }

    private Path safePath(Path relative) {
        Path originals = root.resolve("originals").normalize();
        Path resolved = root.resolve(relative).normalize();
        if (relative.isAbsolute() || !resolved.startsWith(originals)) {
            throw new DocumentApiException(HttpStatus.INTERNAL_SERVER_ERROR, "invalid_storage_path",
                    "La ruta interna del documento no es válida");
        }
        return resolved;
    }

    private void moveWithoutOverwrite(Path source, Path target) throws IOException {
        Files.move(source, target);
    }

    private void deleteFileIfTransactionRollsBack(Path path) {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCompletion(int status) {
                if (status != TransactionSynchronization.STATUS_COMMITTED) {
                    deleteQuietly(path);
                }
            }
        });
    }

    private MessageDigest sha256Digest() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is not available", exception);
        }
    }

    private DocumentView documentRow(ResultSet rs, int rowNum) throws SQLException {
        var processedAt = rs.getTimestamp("processed_at");
        var processingStartedAt = rs.getTimestamp("processing_started_at");
        var emailReceivedAt = rs.getTimestamp("email_received_at");
        return new DocumentView(rs.getObject("id", UUID.class), rs.getObject("case_id", UUID.class),
                rs.getString("original_filename"), rs.getString("mime_type"), rs.getLong("file_size"),
                rs.getString("source"), rs.getString("status"), (Integer) rs.getObject("page_count"),
                rs.getBoolean("ocr_used"), rs.getTimestamp("created_at").toInstant(),
                processedAt == null ? null : processedAt.toInstant(),
                processingStartedAt == null ? null : processingStartedAt.toInstant(),
                rs.getString("processing_error"), rs.getString("email_sender"),
                rs.getString("email_subject"), rs.getString("email_message_id"),
                emailReceivedAt == null ? null : emailReceivedAt.toInstant());
    }

    private DocumentApiException duplicate() {
        return new DocumentApiException(HttpStatus.CONFLICT, "duplicate_document",
                "El mismo documento ya existe en este expediente");
    }

    private DocumentApiException emptyFile() {
        return new DocumentApiException(HttpStatus.BAD_REQUEST, "empty_file",
                "Debe adjuntar un fichero PDF");
    }

    private DocumentApiException tooLarge() {
        return new DocumentApiException(HttpStatus.PAYLOAD_TOO_LARGE, "file_too_large",
                "El fichero supera el tamaño máximo permitido");
    }

    private void deleteQuietly(Path path) {
        if (path == null) {
            return;
        }
        try {
            Files.deleteIfExists(path);
        } catch (IOException ignored) {
            // The primary error is returned; operators can remove a failed temporary file later.
        }
    }

    private record StoredFile(long size, String sha256) {}

    @FunctionalInterface
    private interface ContentSource {
        InputStream open() throws IOException;
    }
}
