package com.briefcite.api;

import java.net.URI;
import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class AiSummaryController {
    private final AiSummaryService summaries;

    public AiSummaryController(AiSummaryService summaries) {
        this.summaries = summaries;
    }

    @PostMapping("/api/cases/{caseId}/summaries")
    public ResponseEntity<AiSummaryService.SummaryView> request(@PathVariable UUID caseId,
            @AuthenticationPrincipal Jwt jwt) {
        var created = summaries.request(caseId, jwt);
        return ResponseEntity.accepted()
                .location(URI.create("/api/cases/" + caseId + "/summaries/" + created.id()))
                .body(created);
    }

    @GetMapping("/api/cases/{caseId}/summaries/latest")
    public AiSummaryService.SummaryView latest(@PathVariable UUID caseId,
            @AuthenticationPrincipal Jwt jwt) {
        return summaries.latest(caseId, jwt);
    }

    @GetMapping("/api/cases/{caseId}/summaries/{summaryId}")
    public AiSummaryService.SummaryView get(@PathVariable UUID caseId,
            @PathVariable UUID summaryId, @AuthenticationPrincipal Jwt jwt) {
        return summaries.get(caseId, summaryId, jwt);
    }

    @GetMapping("/api/cases/{caseId}/summaries")
    public List<AiSummaryService.SummaryView> history(@PathVariable UUID caseId,
            @AuthenticationPrincipal Jwt jwt) {
        return summaries.history(caseId, jwt);
    }
}
