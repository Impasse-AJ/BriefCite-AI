INSERT INTO clients (id, reference, first_name, last_name, email, phone) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239401', 'CL-DEMO-002', 'Lucía', 'Serrano',
 'lucia.serrano@example.invalid', '+34 000 000 002'),
('7bb9fc0b-5cbf-4da7-a638-789c24239501', 'CL-DEMO-003', 'Nube Clara', 'Tecnología SL',
 'privacidad@nubeclara.example.invalid', '+34 000 000 003'),
('7bb9fc0b-5cbf-4da7-a638-789c24239601', 'CL-DEMO-004', 'Daniel', 'Robles',
 'daniel.robles@example.invalid', '+34 000 000 004'),
('7bb9fc0b-5cbf-4da7-a638-789c24239701', 'CL-DEMO-005', 'Elena', 'Pardo',
 'elena.pardo@example.invalid', '+34 000 000 005');

INSERT INTO cases (id, reference, client_id, title, case_type, status, description) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239402', 'BC-DEMO-002',
 '7bb9fc0b-5cbf-4da7-a638-789c24239401', 'Criptoestafa y rastreo de fondos',
 'CRYPTO_FRAUD', 'ACTIVE',
 'Expediente ficticio: investigación penal y reclamación a plataforma en paralelo.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239502', 'BC-DEMO-003',
 '7bb9fc0b-5cbf-4da7-a638-789c24239501', 'Brecha de seguridad corporativa',
 'DATA_BREACH', 'ACTIVE',
 'Expediente ficticio de una empresa inventada con datos y contactos .invalid.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239602', 'BC-DEMO-004',
 '7bb9fc0b-5cbf-4da7-a638-789c24239601', 'Retirada de contenido en plataforma',
 'CONTENT_REMOVAL', 'ACTIVE',
 'Expediente ficticio pendiente de definir su siguiente actuación.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239702', 'BC-DEMO-005',
 '7bb9fc0b-5cbf-4da7-a638-789c24239701', 'Defensa en procedimiento penal tecnológico',
 'CYBERCRIME_CRIMINAL', 'ACTIVE',
 'Expediente ficticio de defensa penal por hechos y personas inexistentes.');

INSERT INTO case_stages (
    id, case_id, stage_type, route, step, authority, status,
    started_at, ended_at, result, notes
) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239801', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'BANK_CUSTOMER_SERVICE', 'EXTRAJUDICIAL', 'BANK_CLAIM', 'Servicio de atención al cliente',
 'COMPLETED', now() - interval '35 days', now() - interval '20 days',
 'La entidad ficticia rechazó la devolución.', 'Datos íntegramente ficticios.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239802', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'FIRST_INSTANCE', 'CIVIL', 'FIRST_INSTANCE', 'Juzgado de primera instancia',
 'IN_PROGRESS', now() - interval '18 days', NULL, NULL, 'Tramitación demo.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239803', '7bb9fc0b-5cbf-4da7-a638-789c24239402',
 'BROKER_PLATFORM_CLAIM', 'EXTRAJUDICIAL', 'PLATFORM_CLAIM', 'Plataforma ficticia de intercambio',
 'IN_PROGRESS', now() - interval '12 days', NULL, NULL, 'Rastreo y reclamación ficticios.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239804', '7bb9fc0b-5cbf-4da7-a638-789c24239402',
 'CRIMINAL_PROCEEDINGS', 'CRIMINAL', 'INVESTIGATION', 'Juzgado de instrucción',
 'IN_PROGRESS', now() - interval '10 days', NULL, NULL, 'Vía penal simultánea.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239805', '7bb9fc0b-5cbf-4da7-a638-789c24239502',
 'AEPD', 'ADMINISTRATIVE', 'DATA_PROTECTION_PROCEEDING', 'Agencia Española de Protección de Datos',
 'IN_PROGRESS', now() - interval '15 days', NULL, NULL, 'Procedimiento demo.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239806', '7bb9fc0b-5cbf-4da7-a638-789c24239602',
 'CONTENT_PLATFORM', 'PLATFORM', 'NOTICE_AND_ACTION', 'Plataforma ficticia',
 'IN_PROGRESS', now() - interval '4 days', NULL, NULL, 'Sin actuación, espera ni plazo abiertos.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239807', '7bb9fc0b-5cbf-4da7-a638-789c24239702',
 'CRIMINAL_PROCEEDINGS', 'CRIMINAL', 'ORAL_TRIAL', 'Juzgado de lo penal',
 'IN_PROGRESS', now() - interval '25 days', NULL, NULL, 'Defensa penal ficticia.');

INSERT INTO case_actions (
    id, case_id, title, kind, due_at, status, notes
) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239901', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'Preparar documentación para la vista', 'EVIDENCE', now() + interval '4 days', 'OPEN',
 'Actuación demo con datos ficticios.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239902', '7bb9fc0b-5cbf-4da7-a638-789c24239402',
 'Revisar informe de trazabilidad', 'EVIDENCE', now() - interval '2 days', 'OPEN',
 'Actuación interna vencida para demostrar la prioridad.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239903', '7bb9fc0b-5cbf-4da7-a638-789c24239502',
 'Preparar respuesta al requerimiento', 'FILING', now() + interval '3 days', 'OPEN',
 'Actuación próxima ficticia.');

INSERT INTO case_deadlines (
    id, case_id, title, deadline_type, due_at, source,
    calculation_explanation, status
) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239911', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'Vencimiento para alegaciones', 'PRECLUSIVE', now() + interval '1 day',
 'Notificación ficticia del juzgado',
 'Fecha introducida manualmente para la demo; pendiente de verificación profesional.', 'OPEN'),
('7bb9fc0b-5cbf-4da7-a638-789c24239912', '7bb9fc0b-5cbf-4da7-a638-789c24239702',
 'Vencimiento de escrito de defensa', 'PRECLUSIVE', now() - interval '1 day',
 'Diligencia ficticia de ordenación',
 'Fecha vencida creada únicamente para cubrir la prioridad del panel.', 'OPEN');

INSERT INTO case_waits (
    id, case_id, waiting_for, description, started_at, expected_at, status, notes
) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239921', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'BANK', 'Respuesta de la entidad a la propuesta', now() - interval '6 days',
 now() + interval '5 days', 'OPEN', 'Espera ficticia.'),
('7bb9fc0b-5cbf-4da7-a638-789c24239922', '7bb9fc0b-5cbf-4da7-a638-789c24239502',
 'AUTHORITY', 'Contestación al escrito de alegaciones', now() - interval '20 days',
 now() - interval '2 days', 'OPEN', 'Espera ficticia superada.');

INSERT INTO communications (
    id, case_id, direction, channel, counterparty_type, occurred_at,
    sender, subject, summary, provider_message_id
) VALUES
('7bb9fc0b-5cbf-4da7-a638-789c24239931', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'INBOUND', 'EMAIL', 'CLIENT', now() - interval '9 days',
 'carlos.martinez@example.invalid', 'Consulta sobre el expediente',
 'El cliente ficticio solicita una actualización.', 'demo-client-message-1@example.invalid'),
('7bb9fc0b-5cbf-4da7-a638-789c24239932', '7bb9fc0b-5cbf-4da7-a638-789c24239302',
 'INBOUND', 'EMAIL', 'CLIENT', now() - interval '2 days',
 'carlos.martinez@example.invalid', 'Seguimiento de la consulta',
 'Seguimiento ficticio aún sin atender.', 'demo-client-message-2@example.invalid');

INSERT INTO case_access (case_id, user_id)
SELECT c.id, u.id
FROM cases c
CROSS JOIN users u
WHERE c.reference LIKE 'BC-DEMO-%'
  AND u.role = 'ADMIN'
  AND u.enabled
ON CONFLICT DO NOTHING;

DROP TRIGGER trg_cases_normalize_legacy_demo_status ON cases;
DROP FUNCTION normalize_legacy_demo_case_status();
