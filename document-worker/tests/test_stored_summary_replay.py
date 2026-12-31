from pathlib import Path
from uuid import uuid4

from ai_summary import AnthropicProvider, InputSource, SectionCatalog, verify_result
from evals.replay_stored_summary import replay_stored_summary

CATALOG = SectionCatalog.load(Path(__file__).parents[1] / 'summary-sections.json')


def stored(texts, quote, *, assignments=None, kind='FACT', checklist_key=None):
    assignments = assignments if assignments is not None else list(range(len(texts)))
    citations = [dict(id=f'c{i}', statementId=f's{i}', sourceKind='STAGE', sourceId='stage',
                      quotedText=quote) for i in assignments]
    return {'servedModel': 'offline', 'inputTokens': 12, 'outputTokens': 34,
            'content': {'sections': [{'key': 'facts', 'statements': [
                dict(id=f's{i}', text=text, citationIds=[f'c{i}'] if i in assignments else [],
                     statementKind=kind, checklistKey=checklist_key)
                for i, text in enumerate(texts)]}]}, 'citations': citations}


def test_offline_reconstruction_removes_complete_literal_and_preserves_citation(monkeypatch):
    monkeypatch.setattr(AnthropicProvider, '__init__', lambda *_: (_ for _ in ()).throw(
        AssertionError('No provider permitted')))
    quote = 'no  procede  acceder  a  su  solicitud  de devolución'
    saved = stored(['La entidad rechazó la devolución: ' + quote], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert result.statements[0].text == 'La entidad rechazó la devolución'
    assert result.statements[0].citations[0].cited_text == quote
    assert metadata['lossy'] is True and metadata['providerCalls'] == 0
    assert metadata['lostSourcePairs'] == metadata['lostCitationIdentities'] == 0
    assert result.input_tokens == 12 and result.output_tokens == 34


def test_split_tracking_literal_only_joins_with_complete_quote_proof():
    quote = 'Autoridad: Servicio de Atención al Cliente\nEstado: Terminado\nInicio: 4 oct 2022\nFin: 28 oct 2022'
    saved = stored(['La vía extrajudicial está concluida: Autoridad: Servicio de Atención al Cliente',
                    'Estado: Terminado', 'Inicio: 4 oct 2022', 'Fin: 28 oct 2022'], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert len(result.statements) == 1
    assert result.statements[0].text == 'La vía extrajudicial está concluida'
    assert metadata['joinedStatementBoundaries'] == 3
    assert metadata['reconstructedCitations'] == 1
    assert metadata['originalCitations'] == 4


def test_no_join_when_any_crossed_statement_does_not_have_that_citation():
    quote = 'Estado: Terminado\nInicio: 4 oct 2022'
    saved = stored(['Estado: Terminado', 'Inicio: 4 oct 2022'], quote, assignments=[0])
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert len(result.statements) == 2
    assert metadata['joinedStatementBoundaries'] == 0


def test_adjacent_statements_are_never_joined_without_quote_evidence():
    saved = stored(['La entidad negó el pago.', 'Se espera una respuesta.'],
                   'Una cita distinta sin literal visible.')
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert [s.text for s in result.statements] == ['La entidad negó el pago.', 'Se espera una respuesta.']
    assert metadata['joinedStatementBoundaries'] == 0
    assert len(result.statements[0].citations) == len(result.statements[1].citations) == 1


def test_paraphrase_keeps_own_text_and_verifies_against_the_original_quote():
    case_id = uuid4()
    quote = 'La entidad no accede a la devolución de 1500 euros.'
    saved = stored(['La entidad rechazó devolver 1.500 € al cliente.'], quote)
    result, _ = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    source = InputSource(case_id, 'STAGE', 'stage', 'Trámite', quote)
    content, citations = verify_result(case_id, result, (source,), CATALOG.sections)
    assert citations[0]['verified'] is True
    facts = next(section for section in content['sections'] if section['key'] == 'facts')
    assert facts['statements'][0]['citationStatus'] == 'VERIFIED'
    assert facts['statements'][0]['text'] == 'La entidad rechazó devolver 1.500 € al cliente.'


def test_only_literal_is_retained_without_field_labels_and_with_measurable_warning():
    quote = 'Se espera a: Juzgado\nEstado: Abierta'
    saved = stored(['Se espera a: Juzgado', 'Estado: Abierta'], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert len(result.statements) == 1
    assert 'Juzgado' in result.statements[0].text
    assert 'Se espera a:' not in result.statements[0].text
    assert result.statements[0].parser_warnings
    assert metadata['crossStatementMatches'] == 1


def test_metadata_restores_tags_without_inventing_a_key():
    saved = stored(['Ambas partes describen el mismo acceso de forma distinta.'],
                   'Una fuente distinta.', kind='CONTRADICTION')
    result, _ = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert result.statements[0].checklist_state == 'CONTRADICTION'
    assert result.statements[0].checklist_key is None
    assert '[contradiccion:' not in result.statements[0].text


def test_repeated_literal_is_ambiguous_and_does_not_merge_bullets():
    quote = 'La entidad rechazó la petición.'
    saved = stored([quote, quote], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert metadata['ambiguousMatches'] == 1
    assert metadata['joinedStatementBoundaries'] == 0
    assert len(result.statements) == 2


def test_whitespace_is_the_only_matching_normalization():
    quote = 'Estado: Terminado\nInicio: 4 oct 2022'
    saved = stored(['Estado: TERMINADO', 'Inicio: 4 oct 2022'], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert metadata['literalMatches'] == 0
    assert metadata['joinedStatementBoundaries'] == 0
    assert len(result.statements) == 2


def test_substantial_exact_excerpt_crosses_old_split_without_complete_quote():
    quote = ('Órgano: Servicio de Atención al Cliente\n'
             'Estado: Terminado\nInicio: 4 oct 2022\nFin: 28 oct 2022\n'
             'Observaciones: La respuesta de la entidad consta en el expediente.')
    saved = stored(['La vía extrajudicial está concluida: Estado: Terminado',
                    'Inicio: 4 oct 2022', 'Fin: 28 oct 2022'], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert len(result.statements) == 1
    assert result.statements[0].text == 'La vía extrajudicial está concluida'
    assert result.statements[0].citations[0].cited_text == quote
    assert metadata['fullQuoteMatches'] == 0
    assert metadata['excerptMatches'] == 1
    assert metadata['joinedStatementBoundaries'] == 2
    assert metadata['lostCitationIdentities'] == 0


def test_excerpt_cannot_cross_a_statement_without_the_citation():
    quote = ('Órgano: Servicio de Atención al Cliente\n'
             'Estado: Terminado\nInicio: 4 oct 2022\nFin: 28 oct 2022\n'
             'Observaciones: La respuesta consta en el expediente.')
    saved = stored(['La vía extrajudicial está concluida: Estado: Terminado',
                    'Inicio: 4 oct 2022', 'Fin: 28 oct 2022'], quote, assignments=[0, 2])
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert len(result.statements) == 3
    assert metadata['joinedStatementBoundaries'] == 0


def test_repeated_excerpt_in_another_linked_statement_is_ambiguous():
    excerpt = 'Estado: Terminado Inicio: 4 oct 2022 Fin: 28 oct 2022'
    quote = 'Órgano: Servicio de Atención al Cliente ' + excerpt + ' Observaciones: Sin novedades.'
    saved = stored(['La vía está concluida: ' + excerpt, 'Otra copia: ' + excerpt], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert metadata['excerptMatches'] == 0
    assert metadata['ambiguousMatches'] > 0
    assert len(result.statements) == 2


def test_short_inline_data_and_unanchored_common_prose_do_not_become_excerpts():
    quote = 'La reclamación se presentó el 4 oct 2022 ante la entidad.'
    saved = stored(['Según el cliente, el 4 oct 2022 se presentó una reclamación.'], quote)
    result, metadata = replay_stored_summary(saved, CATALOG, 'BANK_FRAUD')
    assert metadata['excerptMatches'] == 0
    assert result.statements[0].text == saved['content']['sections'][0]['statements'][0]['text']
    unanchored = stored(['El informe expone que la reclamación se presentó el 4 oct 2022 ante la entidad.'], quote)
    _, metadata = replay_stored_summary(unanchored, CATALOG, 'BANK_FRAUD')
    assert metadata['excerptMatches'] == 0
