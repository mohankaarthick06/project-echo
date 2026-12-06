import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  AlertTriangle,
  Database,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  deleteDocument,
  extractApiError,
  getDocument,
  listDocuments,
  loadDemoCorpus,
  reindexDocument,
  uploadDocument,
} from "../api/documents";
import { useScope } from "../context/ScopeContext";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from "../components/common/StateViews";
import { formatBytes, formatDate } from "../utils/formatters";

const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".pptx"];
const KNOWLEDGE_TYPES = [
  "general",
  "technical_report",
  "postmortem",
  "meeting_transcript",
  "runbook",
  "architecture",
];

export default function Documents() {
  const { organizationId, projectId } = useScope();
  const { hash } = useLocation();
  const fileInputRef = useRef(null);
  const uploadRef = useRef(null);

  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [knowledgeType, setKnowledgeType] = useState("general");
  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [loadingDemo, setLoadingDemo] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listDocuments({ organizationId, projectId, limit: 100 });
      setDocuments(data.items || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load documents"));
    } finally {
      setLoading(false);
    }
  }, [organizationId, projectId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (hash === "#upload") {
      uploadRef.current?.focus();
    }
  }, [hash]);

  const validateAndUpload = async (file) => {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      toast.error("Only PDF, DOCX, and PPTX files are supported.");
      return;
    }
    if (file.size === 0) {
      toast.error("Cannot upload an empty file.");
      return;
    }

    setUploadProgress(0);
    try {
      const result = await uploadDocument(
        { file, organizationId, projectId, knowledgeType },
        (evt) => {
          if (evt.total) {
            setUploadProgress(Math.round((evt.loaded / evt.total) * 100));
          }
        }
      );
      if (result?.ingestion?.state === "failed") {
        toast.error(result.ingestion.error_message || "Document processing failed");
      } else {
        toast.success(`Uploaded & indexed ${file.name}`);
      }
      await load();
    } catch (err) {
      toast.error(extractApiError(err, `Upload failed for ${file.name}`));
    } finally {
      setUploadProgress(null);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) validateAndUpload(file);
  };

  const handleReindex = async (docId) => {
    try {
      const result = await reindexDocument({ documentId: docId, organizationId, projectId });
      if (result?.ingestion?.state === "failed") {
        toast.error(result.ingestion.error_message || "Reindex failed");
      } else {
        toast.success("Document reindexed");
      }
      await load();
    } catch (err) {
      toast.error(extractApiError(err, "Reindex failed"));
    }
  };

  const handleDelete = async (docId, name) => {
    try {
      await deleteDocument({ documentId: docId, organizationId, projectId });
      toast.success(`Deleted ${name}`);
      if (selectedDoc?.id === docId) setSelectedDoc(null);
      await load();
    } catch (err) {
      toast.error(extractApiError(err, "Delete failed"));
    }
  };

  const handleInspect = async (docId) => {
    try {
      const detail = await getDocument({ documentId: docId, organizationId, projectId });
      setSelectedDoc(detail);
    } catch (err) {
      toast.error(extractApiError(err, "Could not fetch document details"));
    }
  };

  const handleLoadDemo = async () => {
    setLoadingDemo(true);
    try {
      const res = await loadDemoCorpus({ organizationId, projectId });
      toast.success(
        `Loaded ${res.ingested_count} new / ${res.existing_count} existing docs (${res.total_chunks} chunks)`
      );
      await load();
    } catch (err) {
      toast.error(extractApiError(err, "Failed to load demo corpus"));
    } finally {
      setLoadingDemo(false);
    }
  };

  const filteredDocs = useMemo(() => {
    return documents.filter((doc) => {
      const state = doc.ingestion?.state || "";
      if (statusFilter !== "all" && state !== statusFilter) return false;
      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase();
        return (
          doc.source_name.toLowerCase().includes(q) ||
          doc.knowledge_type.toLowerCase().includes(q) ||
          doc.id.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [documents, searchTerm, statusFilter]);

  return (
    <div className="space-y-6">
      {/* Upload Panel */}
      <div id="upload" ref={uploadRef} tabIndex={-1} className="echo-card scroll-mt-20 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Upload Organizational Documents
            </h2>
            <p className="text-xs text-slate-600">
              Supports PDF, DOCX, and PPTX • Embeddings: sentence-transformers/all-MiniLM-L6-v2
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={knowledgeType}
              onChange={(e) => setKnowledgeType(e.target.value)}
              className="echo-input w-44 py-1.5 text-xs"
            >
              {KNOWLEDGE_TYPES.map((kt) => (
                <option key={kt} value={kt}>
                  {kt}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleLoadDemo}
              disabled={loadingDemo}
              className="echo-btn-secondary py-1.5 text-xs"
            >
              <Database className="h-3.5 w-3.5" />
              {loadingDemo ? "Loading..." : "Load Demo Corpus"}
            </button>
          </div>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition ${
            dragActive
              ? "border-echo-blue bg-echo-pale"
              : "border-slate-200 bg-slate-50 hover:border-slate-200"
          }`}
        >
          <UploadCloud className="mb-2 h-8 w-8 text-echo-accent" />
          <p className="text-sm font-medium text-slate-800">
            Drag & drop a PDF, DOCX, or PPTX file here, or click to browse
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Target scope: {organizationId} / {projectId}
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.pptx"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) validateAndUpload(file);
              e.target.value = "";
            }}
          />
        </div>

        {uploadProgress !== null && (
          <div className="mt-3">
            <div className="flex justify-between text-xs text-slate-600 mb-1">
              <span>Uploading and indexing document...</span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full bg-echo-accent transition-all"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {/* Filters & Document Table */}
      <div className="echo-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-1 flex-wrap items-center gap-3">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="search"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Filter by filename or type..."
                className="echo-input pl-9 py-1.5 text-xs"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="echo-input w-40 py-1.5 text-xs"
            >
              <option value="all">All Statuses</option>
              <option value="indexed">Indexed</option>
              <option value="processing">Processing</option>
              <option value="failed">Failed</option>
              <option value="deleted">Deleted</option>
            </select>
          </div>
          <button type="button" onClick={load} className="echo-btn-secondary py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingState label="Loading documents..." />
        ) : error ? (
          <ErrorState message={error} onRetry={load} />
        ) : filteredDocs.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No documents found"
            description="Upload a PDF, DOCX, or PPTX file above or adjust your status filter."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-600">
                  <th className="py-3 pr-4">Document</th>
                  <th className="py-3 pr-4">Category</th>
                  <th className="py-3 pr-4">Size</th>
                  <th className="py-3 pr-4">Chunks</th>
                  <th className="py-3 pr-4">Status</th>
                  <th className="py-3 pr-4">Uploaded</th>
                  <th className="py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {filteredDocs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="py-3 pr-4">
                      <button
                        type="button"
                        onClick={() => handleInspect(doc.id)}
                        className="font-medium text-slate-900 hover:text-echo-accent text-left"
                      >
                        {doc.source_name}
                      </button>
                      <p className="text-[10px] text-slate-500">v{doc.version} • {doc.id}</p>
                      {doc.ingestion?.error_message && (
                        <p className="mt-1 inline-flex items-center gap-1 text-[11px] text-rose-800">
                          <AlertTriangle className="h-3 w-3" />
                          {doc.ingestion.error_message}
                        </p>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-slate-700">{doc.knowledge_type}</td>
                    <td className="py-3 pr-4 text-slate-600">{formatBytes(doc.size_bytes)}</td>
                    <td className="py-3 pr-4 text-slate-700">
                      {doc.ingestion?.chunk_count ?? 0}
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={doc.ingestion?.state} />
                    </td>
                    <td className="py-3 pr-4 text-slate-600">{formatDate(doc.created_at)}</td>
                    <td className="py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleReindex(doc.id)}
                          className="rounded p-1.5 text-slate-600 hover:bg-slate-100 hover:text-echo-accent"
                          title="Reindex document"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(doc.id, doc.source_name)}
                          className="rounded p-1.5 text-slate-600 hover:bg-slate-100 hover:text-rose-800"
                          title="Delete document"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Document Details Modal */}
      {selectedDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="echo-card w-full max-w-lg p-5">
            <div className="flex items-start justify-between border-b border-slate-200 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  {selectedDoc.source_name}
                </h3>
                <p className="text-[11px] text-slate-600">{selectedDoc.id}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedDoc(null)}
                className="rounded p-1 text-slate-600 hover:bg-slate-100 hover:text-echo-accent"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div>
                <dt className="text-slate-600">Status</dt>
                <dd className="mt-0.5"><StatusBadge status={selectedDoc.ingestion?.state} /></dd>
              </div>
              <div>
                <dt className="text-slate-600">Chunks Indexed</dt>
                <dd className="mt-0.5 text-slate-800">{selectedDoc.ingestion?.chunk_count}</dd>
              </div>
              <div>
                <dt className="text-slate-600">File Type & Size</dt>
                <dd className="mt-0.5 text-slate-800">
                  {selectedDoc.file_type.toUpperCase()} • {formatBytes(selectedDoc.size_bytes)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-600">Knowledge Type</dt>
                <dd className="mt-0.5 text-slate-800">{selectedDoc.knowledge_type}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-slate-600">SHA-256</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                  {selectedDoc.content_sha256}
                </dd>
              </div>
              {selectedDoc.ingestion?.error_message && (
                <div className="col-span-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-rose-800">
                  {selectedDoc.ingestion.error_message}
                </div>
              )}
            </dl>
          </div>
        </div>
      )}
    </div>
  );
}
