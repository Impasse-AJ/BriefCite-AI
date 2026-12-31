package com.briefcite.api;

import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;

@Service
public class CaseAccessService {
    private final JdbcTemplate jdbc;

    public CaseAccessService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public boolean isAdmin(Jwt jwt) {
        return "ADMIN".equals(jwt.getClaimAsString("role"));
    }

    public UUID userId(Jwt jwt) {
        return UUID.fromString(jwt.getSubject());
    }

    public void requireCase(UUID caseId, Jwt jwt) {
        Long allowed = jdbc.queryForObject(
                "SELECT count(*) FROM case_access WHERE case_id = ? AND user_id = ?",
                Long.class, caseId, userId(jwt));
        if (allowed == null || allowed == 0) {
            throw new DocumentApiException(HttpStatus.NOT_FOUND, "case_not_found",
                    "El expediente no existe o no está disponible");
        }
    }
}
