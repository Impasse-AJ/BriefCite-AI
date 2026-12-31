INSERT INTO clients (id, reference, first_name, last_name, email, phone)
VALUES (
    '7bb9fc0b-5cbf-4da7-a638-789c24239301',
    'CL-DEMO-001', 'Carlos', 'Martínez',
    'carlos.martinez@example.invalid', '+34 000 000 000'
);

INSERT INTO cases (id, reference, client_id, title, case_type, status, description)
VALUES (
    '7bb9fc0b-5cbf-4da7-a638-789c24239302',
    'BC-DEMO-001', '7bb9fc0b-5cbf-4da7-a638-789c24239301',
    'Operaciones bancarias no autorizadas', 'BANK_FRAUD', 'OPEN',
    'Expediente de prueba íntegramente ficticio. No contiene personas, entidades, cuentas ni importes reales.'
);
