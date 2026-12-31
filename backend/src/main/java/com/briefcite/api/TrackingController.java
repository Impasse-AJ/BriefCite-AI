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
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class TrackingController {
    private final TrackingService tracking;
    private final StageTemplateCatalog templates;

    public TrackingController(TrackingService tracking, StageTemplateCatalog templates) {
        this.tracking = tracking;
        this.templates = templates;
    }

    @GetMapping("/api/tracking/stage-templates")
    public List<StageTemplateCatalog.StageTemplate> stageTemplates() {
        return templates.all();
    }

    @GetMapping("/api/tracking/dashboard")
    public TrackingService.Dashboard dashboard(@AuthenticationPrincipal Jwt jwt) {
        return tracking.dashboard(jwt);
    }

    @GetMapping("/api/cases/{caseId}/tracking")
    public TrackingService.CaseTrackingView caseTracking(@PathVariable UUID caseId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.tracking(caseId, jwt);
    }

    @PostMapping("/api/cases/{caseId}/stages")
    public ResponseEntity<TrackingService.StageView> createStage(@PathVariable UUID caseId,
            @RequestBody TrackingService.CreateStage request, @AuthenticationPrincipal Jwt jwt) {
        var created = tracking.createStage(caseId, request, jwt);
        return ResponseEntity.created(URI.create("/api/cases/" + caseId + "/tracking")).body(created);
    }

    @PostMapping("/api/stages/{stageId}/start")
    public TrackingService.StageView startStage(@PathVariable UUID stageId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.transitionStage(stageId, "START",
                new TrackingService.StageTransition(null, null), jwt);
    }

    @PostMapping("/api/stages/{stageId}/suspend")
    public TrackingService.StageView suspendStage(@PathVariable UUID stageId,
            @RequestBody TrackingService.StageTransition request,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.transitionStage(stageId, "SUSPEND", request, jwt);
    }

    @PostMapping("/api/stages/{stageId}/resume")
    public TrackingService.StageView resumeStage(@PathVariable UUID stageId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.transitionStage(stageId, "RESUME",
                new TrackingService.StageTransition(null, null), jwt);
    }

    @PostMapping("/api/stages/{stageId}/complete")
    public TrackingService.StageView completeStage(@PathVariable UUID stageId,
            @RequestBody TrackingService.StageTransition request,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.transitionStage(stageId, "COMPLETE", request, jwt);
    }

    @PostMapping("/api/stages/{stageId}/cancel")
    public TrackingService.StageView cancelStage(@PathVariable UUID stageId,
            @RequestBody(required = false) TrackingService.StageTransition request,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.transitionStage(stageId, "CANCEL", request, jwt);
    }

    @PostMapping("/api/cases/{caseId}/actions")
    public ResponseEntity<TrackingService.ActionView> createAction(@PathVariable UUID caseId,
            @RequestBody TrackingService.CreateAction request, @AuthenticationPrincipal Jwt jwt) {
        var created = tracking.createAction(caseId, request, jwt);
        return ResponseEntity.created(URI.create("/api/actions/" + created.id())).body(created);
    }

    @PostMapping("/api/actions/{actionId}/complete")
    public TrackingService.ActionView completeAction(@PathVariable UUID actionId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishAction(actionId, false, jwt);
    }

    @PostMapping("/api/actions/{actionId}/cancel")
    public TrackingService.ActionView cancelAction(@PathVariable UUID actionId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishAction(actionId, true, jwt);
    }

    @PostMapping("/api/cases/{caseId}/deadlines")
    public ResponseEntity<TrackingService.DeadlineView> createDeadline(@PathVariable UUID caseId,
            @RequestBody TrackingService.CreateDeadline request, @AuthenticationPrincipal Jwt jwt) {
        var created = tracking.createDeadline(caseId, request, jwt);
        return ResponseEntity.created(URI.create("/api/deadlines/" + created.id())).body(created);
    }

    @PostMapping("/api/deadlines/{deadlineId}/verify")
    public TrackingService.DeadlineView verifyDeadline(@PathVariable UUID deadlineId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.verifyDeadline(deadlineId, jwt);
    }

    @PostMapping("/api/deadlines/{deadlineId}/complete")
    public TrackingService.DeadlineView completeDeadline(@PathVariable UUID deadlineId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishDeadline(deadlineId, false, jwt);
    }

    @PostMapping("/api/deadlines/{deadlineId}/cancel")
    public TrackingService.DeadlineView cancelDeadline(@PathVariable UUID deadlineId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishDeadline(deadlineId, true, jwt);
    }

    @PostMapping("/api/cases/{caseId}/waits")
    public ResponseEntity<TrackingService.WaitView> createWait(@PathVariable UUID caseId,
            @RequestBody TrackingService.CreateWait request, @AuthenticationPrincipal Jwt jwt) {
        var created = tracking.createWait(caseId, request, jwt);
        return ResponseEntity.created(URI.create("/api/waits/" + created.id())).body(created);
    }

    @PostMapping("/api/waits/{waitId}/received")
    public TrackingService.WaitView receiveWait(@PathVariable UUID waitId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishWait(waitId, false, jwt);
    }

    @PostMapping("/api/waits/{waitId}/cancel")
    public TrackingService.WaitView cancelWait(@PathVariable UUID waitId,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.finishWait(waitId, true, jwt);
    }

    @PostMapping("/api/cases/{caseId}/responses")
    public ResponseEntity<TrackingService.ResponseView> registerResponse(@PathVariable UUID caseId,
            @RequestBody TrackingService.RegisterResponse request, @AuthenticationPrincipal Jwt jwt) {
        var created = tracking.registerResponse(caseId, request, jwt);
        return ResponseEntity.created(URI.create("/api/responses/" + created.id())).body(created);
    }

    @PostMapping("/api/responses/{responseId}/undo")
    public TrackingService.ResponseView undoResponse(@PathVariable UUID responseId,
            @RequestBody(required = false) TrackingService.UndoResponse request,
            @AuthenticationPrincipal Jwt jwt) {
        return tracking.undoResponse(responseId, request, jwt);
    }

    @PostMapping("/api/cases/{caseId}/close")
    public ResponseEntity<Void> closeCase(@PathVariable UUID caseId,
            @RequestBody TrackingService.CloseCase request, @AuthenticationPrincipal Jwt jwt) {
        tracking.closeCase(caseId, request, jwt);
        return ResponseEntity.noContent().build();
    }
}
