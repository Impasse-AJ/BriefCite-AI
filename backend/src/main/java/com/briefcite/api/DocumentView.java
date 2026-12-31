package com.briefcite.api;

import java.time.Instant;
import java.util.UUID;

public record DocumentView(UUID id, UUID caseId, String originalFilename,
        String mimeType, long fileSize, String source, String status, Integer pageCount,
        boolean ocrUsed, Instant createdAt, Instant processedAt, Instant processingStartedAt,
        String processingError, String emailSender,
        String emailSubject, String emailMessageId, Instant emailReceivedAt) {}
