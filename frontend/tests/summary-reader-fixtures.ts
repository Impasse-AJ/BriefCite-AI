import type { AiSummary, Case, Client, Document, StageTemplate, SummaryCitation, SummaryStatement, Tracking } from "../src/types";

// Fictitious records only: structure matches the reviewed 72-statement summary.
// Nothing is copied from production, and the harness never requests an AI model.
export const sectionDefinitions = [
  ["executive", "Situación en tres líneas", 4],
  ["identification", "Identificación", 8],
  ["facts", "Hechos y cronología", 16],
  ["evidence", "Documentación y prueba", 8],
  ["procedural_status", "Situación procesal", 12],
  ["next_steps", "Próximos hitos", 10],
  ["client_communication", "Comunicación con el cliente", 7],
  ["gaps", "Lagunas", 7],
] as const;
export const caseItem: Case = {
  id: "case-reader-fixture", reference: "BC-FICTICIO-042", clientId: "client-reader-fixture",
  title: "Transferencias discutidas en una cuenta de prueba", caseType: "BANK_FRAUD", status: "ACTIVE",
  description: "Ejemplo enteramente ficticio para comprobar la lectura del resumen.",
  outcomeAssessment: null, terminationType: null, outcomeReason: null, terminationOtherExplanation: null,
  closedAt: null, closedBy: null, createdAt: "2026-10-19T10:00:00Z", updatedAt: "2026-10-19T10:00:00Z",
};
export const client: Client = { id: caseItem.clientId, reference: "CL-FICTICIO-042", firstName: "Alicia",
  lastName: "Ejemplo Inventado", email: "alicia@example.invalid", phone: null };
export const templates: StageTemplate[] = [{ type: "BANK_CUSTOMER_SERVICE", label: "Reclamación a la entidad",
  route: "EXTRAJUDICIAL", routeLabel: "Extrajudicial", step: "BANK_CLAIM", stepLabel: "Reclamación bancaria",
  defaultAuthority: "Servicio de Atención al Cliente de Entidad de Prueba" }];
export const tracking: Tracking = { caseId: caseItem.id, stages: [{ id: "stage-reader", stageType: templates[0].type,
  route: templates[0].route, step: templates[0].step, authority: templates[0].defaultAuthority,
  status: "COMPLETED", startedAt: "2026-06-10T00:00:00Z", endedAt: "2026-06-25T00:00:00Z",
  reviewAt: null, result: "Respuesta recibida", notes: null }], actions: [], deadlines: [], communications: [], responses: [],
  waits: [{ id: "wait-reader", waitingFor: "COURT", description: "Se espera la contestación al escrito ficticio.",
    startedAt: "2026-10-01T00:00:00Z", expectedAt: "2026-10-25T00:00:00Z", status: "OPEN", closedAt: null,
    sourceActionId: null, notes: null, overdue: false }] };
export const documents: Document[] = Array.from({ length: 8 }, (_, index) => ({
  id: `document-reader-${index + 1}`, originalFilename: `DOC-${String(index + 1).padStart(2, "0")}_Documento-ficticio-de-demostracion-${index + 1}.pdf`,
  fileSize: 120000 + index * 1000, status: "PROCESSED", pageCount: 2, processingError: null,
  createdAt: "2026-10-19T10:00:00Z",
}));
export const technicalWarning = "SECTION_TOO_LONG: detalle técnico ficticio reservado a administración.";
const textBySection: Record<string, string[]> = {
  executive: ["La clienta reclama dos transferencias que afirma no haber autorizado, por un total de 2.400 euros.",
    "La reclamación a la entidad está terminada y consta un escrito presentado en primera instancia.",
    "Está pendiente revisar la respuesta al escrito y confirmar con la clienta la documentación disponible.",
    "La documentación incorpora la versión de la clienta y la respuesta de la entidad de prueba."],
  identification: ["La clienta es Alicia Ejemplo Inventado, identificada en la documentación ficticia.",
    "La parte contraria es Entidad de Prueba, S.A., denominación inventada para este ejemplo.",
    "La reclamación se refiere a dos transferencias de 1.200 euros cada una.",
    "El escrito de presentación identifica el expediente de prueba y el órgano destinatario."],
  facts: ["4 de junio de 2026: la clienta recibió un mensaje que la dirigía a una página de prueba.",
    "5 de junio de 2026: el extracto registra una transferencia de 1.200 euros a un beneficiario ficticio.",
    "6 de junio de 2026: la clienta comunicó a la entidad que desconocía las dos operaciones.",
    "La entidad afirma que revisó sus registros de acceso antes de contestar la reclamación."],
  evidence: ["El mensaje aportado permite conocer las instrucciones que recibió la clienta, según su relato.",
    "El extracto ficticio recoge las fechas y los importes de las operaciones discutidas.",
    "La respuesta de la entidad contiene su explicación de los accesos y de la autenticación.",
    "El escrito de reclamación incorpora una relación de documentos aportados por la clienta."],
  procedural_status: ["La reclamación extrajudicial consta terminada con la respuesta de la entidad de prueba.",
    "El escrito presentado identifica la vía civil y el órgano al que se dirige.",
    "Se registró la revisión interna de la respuesta recibida, sin anticipar su resultado jurídico."],
  next_steps: ["Se espera la respuesta al escrito registrado en el seguimiento del expediente.",
    "Está anotada la revisión de las notificaciones recibidas por el despacho.",
    "La fecha interna para revisar la documentación consta en el seguimiento, sin cómputo automático."],
  client_communication: ["Puede informarse a la clienta de que la reclamación extrajudicial ya tiene respuesta.",
    "Conviene pedirle el justificante de la primera comunicación con la entidad.",
    "Puede preguntársele si conserva el mensaje completo y la dirección a la que accedió.",
    "La última comunicación registrada recoge que la clienta mantiene su reclamación."],
  gaps: ["No consta el justificante de recepción de la primera reclamación.",
    "No consta el contenido completo de la conversación inicial con la entidad.",
    "No consta una fecha confirmada para la siguiente comunicación del órgano destinatario."]
};
// A separate v10 variant exercises the longest supported executive section.
// The historical 72-statement fixture keeps its saved title and four bullets.
const executiveSixSentences = [
  "La clienta recibió un mensaje que aparentaba proceder de su entidad e introdujo una clave en la página enlazada, según relata en su comunicación ficticia.",
  "Reclama la devolución de dos transferencias de 1.200 euros cada una, por un total de 2.400 euros que afirma no haber autorizado.",
  "La entidad de prueba rechaza la devolución y sostiene que sus registros acreditan la confirmación de las operaciones mediante las credenciales de la clienta.",
  "La reclamación ante el servicio de atención al cliente está terminada y consta un escrito presentado en primera instancia civil.",
  "El siguiente paso registrado es revisar la contestación al escrito y comprobar con la clienta qué justificantes conserva, sin calcular ningún plazo jurídico.",
  "La clienta refiere haber facilitado una clave; la entidad afirma que confirmó además un segundo dato, sin que este resumen decida entre ambos relatos.",
];
function citation(statementId: string, index: number, alternate = false): SummaryCitation {
  const document = documents[(index + (alternate ? 1 : 0)) % documents.length];
  const quote = alternate ? "La entidad afirma que la clienta confirmó dos datos de acceso."
    : `El documento ficticio ${index % 8 + 1} describe los antecedentes y la comunicación de la clienta.`;
  const isTracking = index % 5 === 0 && !alternate;
  return { id: `${statementId}-citation-${alternate ? 2 : 1}`, statementId, sourceKind: isTracking ? "STAGE" : "TEXT_BLOCK",
    sourceId: isTracking ? "stage-reader" : `block-reader-${index}-${alternate ? 2 : 1}`,
    quotedText: isTracking ? "Reclamación bancaria. Autoridad: Servicio de Atención al Cliente de Entidad de Prueba. Estado: Terminado." : quote,
    verified: true, verificationMessage: null, documentId: isTracking ? null : document.id,
    documentName: isTracking ? null : document.originalFilename, pageNumber: isTracking ? null : 1, sourceTitle: isTracking ? "Trámite de prueba" : null,
    sourceBlocks: isTracking ? [] : [{ id: `block-${index}`, blockIndex: 0, extractionMethod: "NATIVE",
      xMin: 30, yMin: 40, xMax: 500, yMax: 60, startChar: 0, endChar: quote.length }] };
}
export function summaryFixture(variant: string): AiSummary {
  if (variant === "real-shape" || variant === "real-shape-two-review") {
    const summary = realShapeSummaryFixture();
    if (variant === "real-shape-two-review") {
      const second = summary.content!.sections.find(section => section.key === "facts")!.statements[0];
      second.citationStatus = "UNVERIFIED";
      const source = summary.citations!.find(citation => citation.id === second.citationIds[0])!;
      source.verified = false;
      source.verificationMessage = "Segundo dato ficticio pendiente de revisión.";
    }
    return summary;
  }
  const allCitations: SummaryCitation[] = [];
  let sequence = 0;
  const sections = sectionDefinitions.map(([key, title, count]) => {
    const isExecutiveSix = variant === "executive-six" && key === "executive";
    const statements: SummaryStatement[] = Array.from({ length: variant === "empty" ? 0 : variant === "short" ? (key === "executive" || key === "gaps" ? 1 : 0) : isExecutiveSix ? 6 : count }, (_, index) => {
      const id = `${key}-${index + 1}`;
      const source = citation(id, sequence++);
      const isGap = key === "gaps";
      const text = isExecutiveSix ? executiveSixSentences[index] : textBySection[key][index % textBySection[key].length];
      allCitations.push(source);
      return { id, text, statementKind: isGap ? "MISSING" : "FACT", citationIds: isGap ? [] : [source.id],
        citationStatus: isGap ? "MISSING" : "VERIFIED", policyWarnings: [] };
    });
    if (variant !== "empty" && variant !== "short") {
      if (key === "facts") statements[5].policyWarnings = [technicalWarning];
      if (key === "evidence") {
        statements[3].citationStatus = "UNVERIFIED";
        statements[3].policyWarnings = ["Dato no encontrado en la fuente: 2.800 euros."];
        const unverified = allCitations.find(source => source.id === statements[3].citationIds[0])!;
        unverified.verified = false; unverified.verificationMessage = "El dato no aparece en el fragmento de origen.";
      }
      if (key === "procedural_status") {
        statements[4].citationStatus = "MISSING"; statements[4].citationIds = [];
        statements[4].text = "La presentación del segundo escrito requiere comprobarse en el registro de origen.";
      }
      if (key === "gaps") {
        const conflicts = ["El cliente refiere haber introducido una clave; la entidad afirma que introdujo además un segundo dato.",
          "La clienta sitúa la comunicación el 6 de junio; la entidad afirma que la recibió el 8 de junio."];
        for (let index = 0; index < conflicts.length; index++) {
          const sourceA = citation(statements[index].id, index + 2), sourceB = citation(statements[index].id, index + 2, true);
          allCitations.push(sourceA, sourceB);
          statements[index] = { ...statements[index], text: conflicts[index], statementKind: "CONTRADICTION",
            citationStatus: "VERIFIED", citationIds: [sourceA.id, sourceB.id] };
        }
        // A complete sentence is kept intact when attribution cannot be split reliably.
        statements[1].text = "Los dos relatos describen un alcance distinto de la comunicación inicial y requieren contraste conjunto.";
      }
    }
    return { key, title: isExecutiveSix ? "Situación del asunto" : title, statements };
  });
  const referenced = new Set(sections.flatMap(section => section.statements.flatMap(statement => statement.citationIds)));
  return { id: "summary-reader-fixture", caseId: caseItem.id, version: 3, status: "COMPLETED", provider: "mock",
    requestedModel: "mock", servedModel: "simulado de demostración", requestedBy: "user-reader-fixture",
    requestedAt: "2026-10-19T10:00:00Z", processingStartedAt: null, completedAt: "2026-10-19T10:00:01Z",
    attempts: 1, maxAttempts: 1, inputFingerprint: "synthetic-reader-fixture", sectionsConfigVersion: "reader-fixture",
    inputTokens: 0, outputTokens: 0, errorCode: null, errorMessage: null, stale: false,
    content: { sections }, citations: [...new Map(allCitations.filter(source => referenced.has(source.id)).map(source => [source.id, source])).values()] };
}


// Synthetic stress fixture: the saved shape reviewed for BC-DEMO-006 v5,
// with invented copy and quotes. It contains no production records.
export const realShapeSectionCounts = [1, 6, 15, 8, 9, 7, 6, 5] as const;
const realShapeExecutive = [
  "La clienta ficticia recibió un mensaje que aparentaba proceder de su entidad y abrió el enlace descrito en su comunicación de prueba.",
  "Después detectó dos transferencias de 1.200 euros y manifestó que no las había autorizado.",
  "La entidad de demostración sostiene que las operaciones se confirmaron mediante las credenciales que figuran en su registro simulado.",
  "El extracto aportado recoge ambos movimientos y la reclamación enumera los justificantes disponibles.",
  "La respuesta del servicio de atención al cliente consta incorporada y el seguimiento registra la presentación de un escrito ante el órgano ficticio.",
  "Permanece pendiente revisar la contestación y contrastar los relatos con los documentos aportados, conservando la atribución de cada versión.",
  "La siguiente actuación registrada consiste en comprobar las notificaciones y solicitar a la clienta los justificantes que todavía no se han localizado.",
].join(" ");
function realShapeSummaryFixture(): AiSummary {
  const base = summaryFixture("empty");
  const citations: SummaryCitation[] = [];
  // 14 + (1+2+3+4+5+6+7+8) + 34*2 + 14*3 = 160.
  const counts = [14, ...Array.from({ length: 56 }, (_, index) => index < 8 ? index + 1 : index < 42 ? 2 : 3)];
  const executiveSources: [number | null, number | null][] = [
    [4, 1], [5, 2], [5, 1], [5, 1], [6, 1], [null, null], [1, 1],
    [7, 2], [4, 1], [5, 2], [6, 1], [null, null], [1, 1], [7, 1],
  ];
  let statementIndex = 0;
  base.content = { sections: sectionDefinitions.map(([key, title], sectionIndex) => ({
    key, title: key === "executive" ? "Situación del asunto" : title,
    statements: Array.from({ length: realShapeSectionCounts[sectionIndex] }, (_, localIndex) => {
      const index = statementIndex++;
      const id = `${key}-${localIndex + 1}`;
      const sources = Array.from({ length: counts[index] }, (_, sourceIndex) => {
        const [documentIndex, page] = index === 0 ? executiveSources[sourceIndex]
          : (index + sourceIndex) % 9 === 8 ? [null, null] : [(index + sourceIndex) % 8, 1 + sourceIndex % 2];
        const document = documentIndex === null ? null : documents[documentIndex];
        const unverified = key === "evidence" && localIndex === 3 && sourceIndex === 0;
        const quote = document
          ? `Fragmento ficticio ${index + 1}.${sourceIndex + 1}: ${document.originalFilename.slice(0, 6)} describe la comunicación ${sourceIndex + 1} y conserva el detalle de los antecedentes que debe contrastar el despacho antes de preparar su respuesta. ${index === 0 ? "La persona que redacta el registro distingue los movimientos de la cuenta y los justificantes aportados en momentos distintos; este pasaje se conserva completo para comprobar el scroll propio de la fuente seleccionada." : "El registro de demostración no acredita por sí solo una conclusión jurídica."}`
          : `Reclamación bancaria. Estado: Terminado. Registro ficticio ${index + 1}.${sourceIndex + 1}: consta la revisión interna de la contestación y permanece pendiente comprobar la siguiente notificación.`;
        const result: SummaryCitation = { id: `${id}-citation-${sourceIndex + 1}`, statementId: id,
          sourceKind: document ? "TEXT_BLOCK" : "STAGE", sourceId: document ? `real-block-${index}-${sourceIndex}` : "stage-reader",
          quotedText: quote, verified: !unverified,
          verificationMessage: unverified ? "El dato no aparece en el fragmento de origen." : null,
          documentId: document?.id ?? null, documentName: document?.originalFilename ?? null, pageNumber: page,
          sourceTitle: document ? null : "Seguimiento ficticio",
          sourceBlocks: document ? [{ id: `real-block-${index}-${sourceIndex}`, blockIndex: sourceIndex,
            extractionMethod: "NATIVE", xMin: 30, yMin: 40 + sourceIndex * 30, xMax: 500, yMax: 60 + sourceIndex * 30,
            startChar: 0, endChar: quote.length }] : [] };
        citations.push(result); return result;
      });
      const longText = " El detalle se conserva en una frase extensa para que la revisión compruebe el ajuste de línea, la relación de las referencias con esta viñeta y la continuidad de la lectura incluso cuando el ancho disponible cambia entre el móvil, la tableta y el escritorio.";
      return { id, text: key === "executive" ? realShapeExecutive
          : textBySection[key][localIndex % textBySection[key].length] + (localIndex % 3 === 0 ? longText : ""),
        statementKind: "FACT", citationIds: sources.map(source => source.id),
        citationStatus: sources.some(source => !source.verified) ? "UNVERIFIED" : "VERIFIED",
        policyWarnings: key === "facts" && localIndex === 5 ? [technicalWarning]
          : sources.some(source => !source.verified) ? ["Dato no encontrado en la fuente: 2.800 euros."] : [] } as SummaryStatement;
    }),
  })) };
  return { ...base, id: "summary-real-shape-fixture", version: 5,
    inputFingerprint: "synthetic-real-shape-57-160", sectionsConfigVersion: "real-shape-fixture", citations };
}
