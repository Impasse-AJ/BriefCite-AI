CREATE OR REPLACE FUNCTION ai_case_input_payload(target_case_id uuid)
RETURNS jsonb
LANGUAGE sql
STABLE
AS $$
    SELECT jsonb_build_object(
        'case', jsonb_build_object(
            'id', c.id,
            'reference', c.reference,
            'title', c.title,
            'matter', c.case_type,
            'status', c.status,
            'description', c.description,
            'outcomeAssessment', c.outcome_assessment,
            'terminationType', c.termination_type,
            'outcomeReason', c.outcome_reason,
            'closedAt', c.closed_at
        ),
        'client', jsonb_build_object(
            'id', cl.id,
            'reference', cl.reference,
            'firstName', cl.first_name,
            'lastName', cl.last_name
        ),
        'documents', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                'id', d.id,
                'filename', d.original_filename,
                'source', d.source,
                'status', d.status,
                'sha256', d.sha256,
                'createdAt', d.created_at,
                'processedAt', d.processed_at,
                'pages', COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', p.id,
                        'pageNumber', p.page_number,
                        'widthPt', p.width_pt,
                        'heightPt', p.height_pt,
                        'requiresOcr', p.requires_ocr,
                        'ocrStatus', p.ocr_status,
                        'blocks', COALESCE((
                            SELECT jsonb_agg(jsonb_build_object(
                                'id', b.id,
                                'blockIndex', b.block_index,
                                'text', b.text,
                                'xMin', b.x_min,
                                'yMin', b.y_min,
                                'xMax', b.x_max,
                                'yMax', b.y_max,
                                'extractionMethod', b.extraction_method,
                                'confidence', b.confidence
                            ) ORDER BY b.extraction_method, b.block_index, b.id)
                            FROM document_text_blocks b
                            WHERE b.page_id = p.id
                        ), '[]'::jsonb)
                    ) ORDER BY p.page_number, p.id)
                    FROM document_pages p
                    WHERE p.document_id = d.id
                ), '[]'::jsonb)
            ) ORDER BY d.created_at, d.id)
            FROM documents d
            WHERE d.case_id = c.id
        ), '[]'::jsonb),
        'stages', COALESCE((
            SELECT jsonb_agg(to_jsonb(s) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY s.created_at, s.id)
            FROM case_stages s WHERE s.case_id = c.id
        ), '[]'::jsonb),
        'actions', COALESCE((
            SELECT jsonb_agg(to_jsonb(a) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY a.created_at, a.id)
            FROM case_actions a WHERE a.case_id = c.id
        ), '[]'::jsonb),
        'deadlines', COALESCE((
            SELECT jsonb_agg(to_jsonb(dl) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY dl.due_at, dl.id)
            FROM case_deadlines dl WHERE dl.case_id = c.id
        ), '[]'::jsonb),
        'waits', COALESCE((
            SELECT jsonb_agg(to_jsonb(w) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY w.started_at, w.id)
            FROM case_waits w WHERE w.case_id = c.id
        ), '[]'::jsonb),
        'communications', COALESCE((
            SELECT jsonb_agg(to_jsonb(cm) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY cm.occurred_at, cm.id)
            FROM communications cm WHERE cm.case_id = c.id
        ), '[]'::jsonb),
        'responses', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                'id', rr.id,
                'respondedAt', rr.responded_at,
                'channel', rr.channel,
                'note', rr.note,
                'undoneAt', rr.undone_at,
                'communicationIds', COALESCE((
                    SELECT jsonb_agg(rrc.communication_id ORDER BY rrc.communication_id)
                    FROM response_registration_communications rrc
                    WHERE rrc.response_registration_id = rr.id
                ), '[]'::jsonb)
            ) ORDER BY rr.responded_at, rr.id)
            FROM response_registrations rr WHERE rr.case_id = c.id
        ), '[]'::jsonb)
    )
    FROM cases c
    JOIN clients cl ON cl.id = c.client_id
    WHERE c.id = target_case_id;
$$;

COMMENT ON FUNCTION ai_case_input_payload(uuid) IS
    'Canonical semantic input with block coordinates, shared by API and worker for summary freshness checks.';
