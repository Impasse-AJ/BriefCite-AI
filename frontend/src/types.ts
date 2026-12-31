export type User = {
  id: string;
  email: string;
  name: string;
  role: "ADMIN" | "LAWYER";
  appMode: "real" | "demo";
};

export type Case = {
  id: string;
  reference: string;
  clientId: string;
  title: string;
  caseType: string;
  status: "ACTIVE" | "CLOSED";
  description: string | null;
  outcomeAssessment: string | null;
  terminationType: string | null;
  outcomeReason: string | null;
  terminationOtherExplanation: string | null;
  closedAt: string | null;
  closedBy: string | null;
  createdAt: string;
  updatedAt: string;
};

export type Client = {
  id: string;
  reference: string;
  firstName: string;
  lastName: string;
  email: string | null;
  phone: string | null;
};

export type Document = {
  id: string;
  originalFilename: string;
  fileSize: number;
  status: string;
  pageCount: number | null;
  processingError: string | null;
  createdAt: string;
};

export type DocumentPage = {
  id: string;
  pageNumber: number;
  widthPt: number;
  heightPt: number;
  charCount: number;
  hasTextLayer: boolean;
  requiresOcr: boolean;
  ocrReason: "NO_NATIVE_TEXT" | "IMAGE_WITHOUT_NATIVE_TEXT" | null;
  imageAreaRatio: number;
  text: string;
  ocrStatus: "NOT_REQUIRED" | "PENDING" | "PROCESSING" | "PROCESSED" | "ERROR";
  ocrAttempts: number;
  ocrError: string | null;
  ocrEngine: string | null;
  ocrEngineVersion: string | null;
  ocrRenderDpi: number | null;
  ocrLanguage: string | null;
  ocrConfidence: number | null;
  ocrProcessedAt: string | null;
};

export type TextBlock = {
  blockIndex: number;
  text: string;
  xMin: number;
  yMin: number;
  xMax: number;
  yMax: number;
  extractionMethod: "NATIVE" | "OCR" | "VISION";
  confidence: number | null;
  verified: boolean;
};

export type AttentionItem = {
  category: string;
  caseId: string;
  caseReference: string;
  caseTitle: string;
  itemId: string | null;
  title: string;
  dueAt: string | null;
  sinceAt: string | null;
  verified: boolean;
  verifiedBy: string | null;
  verifiedAt: string | null;
};

export type WaitingItem = {
  id: string;
  caseId: string;
  caseReference: string;
  caseTitle: string;
  waitingFor: string;
  description: string;
  startedAt: string;
  expectedAt: string | null;
  overdue: boolean;
};

export type CaseWithoutNextStep = {
  caseId: string;
  caseReference: string;
  caseTitle: string;
  matter: string;
};

export type Dashboard = {
  requiresAction: AttentionItem[];
  waiting: WaitingItem[];
  withoutNextStep: CaseWithoutNextStep[];
  calculatedAt: string;
  upcomingWindowDays: number;
};

export type StageTemplate = {
  type: string;
  label: string;
  route: string;
  routeLabel: string;
  step: string;
  stepLabel: string;
  defaultAuthority: string;
};

export type Stage = {
  id: string;
  stageType: string;
  route: string;
  step: string;
  authority: string;
  status: string;
  startedAt: string | null;
  endedAt: string | null;
  reviewAt: string | null;
  result: string | null;
  notes: string | null;
};

export type Action = {
  id: string;
  title: string;
  kind: string;
  assigneeId: string | null;
  dueAt: string | null;
  status: string;
  completedAt: string | null;
  sourceDocumentId: string | null;
  notes: string | null;
  overdue: boolean;
};

export type Deadline = {
  id: string;
  title: string;
  deadlineType: string;
  dueAt: string;
  source: string;
  calculationExplanation: string;
  status: string;
  verified: boolean;
  verifiedBy: string | null;
  verifiedAt: string | null;
  completedAt: string | null;
  sourceDocumentId: string | null;
  overdue: boolean;
};

export type Wait = {
  id: string;
  waitingFor: string;
  description: string;
  startedAt: string;
  expectedAt: string | null;
  status: string;
  closedAt: string | null;
  sourceActionId: string | null;
  notes: string | null;
  overdue: boolean;
};

export type Communication = {
  id: string;
  caseId: string;
  direction: string;
  channel: string;
  counterpartyType: string;
  occurredAt: string;
  sender: string | null;
  recipients: string | null;
  subject: string | null;
  summary: string | null;
  providerMessageId: string | null;
  inReplyToId: string | null;
  createdAt: string;
};

export type ResponseRegistration = {
  id: string;
  registeredBy: string;
  respondedAt: string;
  channel: string;
  note: string | null;
  communicationIds: string[];
  undoneAt: string | null;
  undoneBy: string | null;
  undoNote: string | null;
};

export type Tracking = {
  caseId: string;
  stages: Stage[];
  actions: Action[];
  deadlines: Deadline[];
  waits: Wait[];
  communications: Communication[];
  responses: ResponseRegistration[];
};

export type OpenItem = {
  type: "ACTION" | "DEADLINE" | "WAIT";
  id: string;
  title: string;
  dueAt: string | null;
};

export type SummaryCitationSourceBlock = {
  id: string;
  blockIndex: number;
  extractionMethod: "NATIVE" | "OCR" | "VISION";
  xMin: number | null;
  yMin: number | null;
  xMax: number | null;
  yMax: number | null;
  startChar?: number;
  endChar?: number;
};

export type SummaryCitation = {
  id: string;
  statementId: string;
  sourceKind: string;
  sourceId: string;
  quotedText: string;
  verified: boolean;
  verificationMessage: string | null;
  documentId: string | null;
  documentName: string | null;
  pageNumber: number | null;
  sourceTitle: string | null;
  sourceBlocks?: SummaryCitationSourceBlock[];
};

export type SummaryStatement = {
  id: string;
  text: string;
  citationIds: string[];
  citationStatus: "VERIFIED" | "UNVERIFIED" | "MISSING";
  policyWarnings: string[];
  statementKind?: "FACT" | "FOUND" | "MISSING" | "CONTRADICTION" | "EMPTY";
  checklistKey?: string | null;
};

export type SummaryContent = {
  sections: {
    key: string;
    title: string;
    statements: SummaryStatement[];
  }[];
};

export type AiSummary = {
  id: string;
  caseId: string;
  version: number;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "ERROR";
  provider: string;
  requestedModel: string;
  servedModel: string | null;
  requestedBy: string;
  requestedAt: string;
  processingStartedAt: string | null;
  completedAt: string | null;
  attempts: number;
  maxAttempts: number;
  inputFingerprint: string;
  sectionsConfigVersion: string | null;
  content: SummaryContent | null;
  citations: SummaryCitation[] | null;
  inputTokens: number | null;
  outputTokens: number | null;
  errorCode: string | null;
  errorMessage: string | null;
  stale: boolean;
};
