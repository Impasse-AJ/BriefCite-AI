INSERT INTO clients (id, reference, first_name, last_name, email, phone)
VALUES (
    'e76e1fb3-6fc3-4e83-a006-000000000001', 'CL-DEMO-006',
    'Andrés', 'Vilanova Soler', NULL, NULL
);

INSERT INTO cases (
    id, reference, client_id, title, case_type, status, description, is_demo
) VALUES (
    'e76e1fb3-6fc3-4e83-a006-000000000002', 'BC-DEMO-006',
    'e76e1fb3-6fc3-4e83-a006-000000000001',
    'Smishing y cargos no autorizados', 'BANK_FRAUD', 'ACTIVE',
    'Caso público reconstruido con fines de demostración. Seguimiento basado en '
    'DOC-01 a DOC-08; la documentación se incorporará por correo. '
    'Las fechas internas simuladas se identifican expresamente.',
    true
);

INSERT INTO case_stages (
    id, case_id, stage_type, route, step, authority, status,
    started_at, ended_at, result, notes
) VALUES (
    'e76e1fb3-6fc3-4e83-a006-000000000003',
    'e76e1fb3-6fc3-4e83-a006-000000000002',
    'BANK_CUSTOMER_SERVICE', 'EXTRAJUDICIAL', 'BANK_CLAIM',
    'Servicio de Atención al Cliente de Banco Ejemplo, S.A.', 'COMPLETED',
    TIMESTAMPTZ '2022-10-04 00:00:00+00', TIMESTAMPTZ '2022-10-28 00:00:00+00',
    'Reclamación presentada el 04/10/2022; respuesta denegatoria del 28/10/2022. '
    'La entidad alega negligencia grave del titular.',
    'Reclamación: DOC-05. Respuesta: DOC-06, también recogida en DOC-08. '
    'Constan días, no horas: 00:00 UTC es una convención de almacenamiento.'
), (
    'e76e1fb3-6fc3-4e83-a006-000000000004',
    'e76e1fb3-6fc3-4e83-a006-000000000002',
    'FIRST_INSTANCE', 'CIVIL', 'FIRST_INSTANCE',
    'Juzgado de Primera Instancia de Vallserena que por turno corresponda',
    'IN_PROGRESS', TIMESTAMPTZ '2023-11-21 00:00:00+00', NULL, NULL,
    'Demanda de juicio verbal presentada, fechada el 21/11/2023 en DOC-08. '
    'No consta número de procedimiento, admisión ni fecha de vista. '
    'La fecha del escrito no contiene hora: se usa 00:00 UTC por convención.'
);

INSERT INTO case_waits (
    id, case_id, waiting_for, description, started_at, expected_at, status, notes
) VALUES (
    'e76e1fb3-6fc3-4e83-a006-000000000005',
    'e76e1fb3-6fc3-4e83-a006-000000000002', 'COURT',
    'Notificación sobre la tramitación de la demanda y el señalamiento de la vista',
    TIMESTAMPTZ '2023-11-21 00:00:00+00', NULL, 'OPEN',
    'Espera de seguimiento de la demanda de DOC-08. No consta notificación '
    'ni fecha prevista; no se presupone la admisión del escrito.'
);

INSERT INTO case_actions (
    id, case_id, title, kind, due_at, status, notes
) VALUES (
    'e76e1fb3-6fc3-4e83-a006-000000000006',
    'e76e1fb3-6fc3-4e83-a006-000000000002',
    'Revisar las notificaciones de primera instancia', 'INTERNAL',
    now() + interval '5 days', 'OPEN',
    'Fecha interna simulada para demostrar el panel. No es un plazo procesal '
    'ni procede de una notificación: los documentos no contienen ese vencimiento.'
);

INSERT INTO case_access (case_id, user_id)
SELECT 'e76e1fb3-6fc3-4e83-a006-000000000002'::uuid, id
FROM users
WHERE role = 'ADMIN' AND enabled
ON CONFLICT DO NOTHING;
