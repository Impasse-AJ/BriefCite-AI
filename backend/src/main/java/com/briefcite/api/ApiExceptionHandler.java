package com.briefcite.api;

import java.time.Instant;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.multipart.MaxUploadSizeExceededException;

@RestControllerAdvice
public class ApiExceptionHandler {
    public record ErrorResponse(String code, String message, Instant timestamp) {}
    public record OpenItemsErrorResponse(String code, String message, Instant timestamp,
            List<TrackingService.OpenItem> openItems) {}

    @ExceptionHandler(TrackingService.CaseHasOpenItemsException.class)
    ResponseEntity<OpenItemsErrorResponse> caseHasOpenItems(
            TrackingService.CaseHasOpenItemsException exception) {
        return ResponseEntity.status(HttpStatus.CONFLICT)
                .body(new OpenItemsErrorResponse("case_has_open_items", exception.getMessage(),
                        Instant.now(), exception.openItems()));
    }

    @ExceptionHandler(DocumentApiException.class)
    ResponseEntity<ErrorResponse> documentError(DocumentApiException exception) {
        return ResponseEntity.status(exception.status())
                .body(new ErrorResponse(exception.code(), exception.getMessage(), Instant.now()));
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    ResponseEntity<ErrorResponse> multipartTooLarge() {
        return ResponseEntity.status(HttpStatus.PAYLOAD_TOO_LARGE)
                .body(new ErrorResponse("file_too_large",
                        "El fichero supera el tamaño máximo permitido", Instant.now()));
    }
}
