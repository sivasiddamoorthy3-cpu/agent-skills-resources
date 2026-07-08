import { useState, useEffect, useCallback, useRef, lazy, Suspense } from "react";
import {
  Server,
  Monitor,
  Play,
  RefreshCw,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Terminal,
  ExternalLink,
  Copy,
  Key,
  Shield,
  ChevronDown,
  ChevronUp,
  Wifi,
  WifiOff,
  Settings,
  LogIn,
  Smartphone,
  User,
  Lock,
  PlugZap,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  LabVMProvisionRequest,
  LabVMProvisionResponse,
  LabVMProvisionStatusResponse,
  LabVMStatusResponse,
  LabVMCatalogItem,
  NexusConfig,
  NexusTokenVerifyResponse,
  NexusLoginStatusResponse,
} from "@/types";

type ProvisioningState = "idle" | "provisioning" | "success" | "error";

const SSHTerminal = lazy(() => import("./SSHTerminal"));

export default function LabVMSetup() {
  // Nexus config state
  const [nexusConfig, setNexusConfig] = useState<NexusConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [showTokenSetup, setShowTokenSetup] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const [savingToken, setSavingToken] = useState(false);
  const [tokenSaveMsg, setTokenSaveMsg] = useState("");
  const [verifyResult, setVerifyResult] = useState<NexusTokenVerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);

  // VM provisioning form
  const [form, setForm] = useState<Omit<LabVMProvisionRequest, "username" | "password">>({
    owner_email: "",
    reservation_name: "",
    machine_name: "",
    group_name: "",
    location: "",
    description: "",
    vm_image: "",
    vm_size: "medium",
  });

  const [provisionState, setProvisionState] = useState<ProvisioningState>("idle");
  const [provisionResult, setProvisionResult] = useState<LabVMProvisionResponse | null>(null);
  const [provisionSessionId, setProvisionSessionId] = useState<string>("");
  const [provisionStatus, setProvisionStatus] = useState<LabVMProvisionStatusResponse | null>(null);
  const provisionSessionPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [provisionLiveStatus, setProvisionLiveStatus] = useState<LabVMStatusResponse | null>(null);
  const [provisionPolling, setProvisionPolling] = useState(false);
  const provisionPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [statusResult, setStatusResult] = useState<LabVMStatusResponse | null>(null);
  const [error, setError] = useState<string>("");
  const [catalog, setCatalog] = useState<LabVMCatalogItem[]>([]);
  const [reservations, setReservations] = useState<Record<string, unknown>[]>([]);
  const [, setLoadingCatalog] = useState(false);
  const [loadingReservations, setLoadingReservations] = useState(false);
  const [checkStatusId, setCheckStatusId] = useState("");
  const [copied, setCopied] = useState("");

  // Existing VM connection state
  const [showExistingVM, setShowExistingVM] = useState(false);
  const [existingVMIp, setExistingVMIp] = useState("");
  const [existingVMUser, setExistingVMUser] = useState("ubuntu");
  const [existingVMPassword, setExistingVMPassword] = useState("");
  const [showSSHTerminal, setShowSSHTerminal] = useState(false);

  // NTID Login state
  const [tokenTab, setTokenTab] = useState<"login" | "manual">("login");
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [, setLoginSessionId] = useState("");
  const [loginStatus, setLoginStatus] = useState<NexusLoginStatusResponse | null>(null);
  const [loginInProgress, setLoginInProgress] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchConfig = useCallback(async () => {
    setLoadingConfig(true);
    try {
      const cfg = await api.getLabVMConfig();
      setNexusConfig(cfg);
      // Pre-fill form defaults from config
      if (cfg.username) setForm((f) => ({ ...f, owner_email: f.owner_email || cfg.username }));
    } catch {
      /* config may fail on first load */
    } finally {
      setLoadingConfig(false);
    }
  }, []);

  const fetchCatalog = useCallback(async () => {
    setLoadingCatalog(true);
    try {
      const items = await api.getLabVMCatalog();
      setCatalog(items);
    } catch {
      /* catalog may fail if Nexus is unreachable */
    } finally {
      setLoadingCatalog(false);
    }
  }, []);

  const fetchReservations = useCallback(async () => {
    setLoadingReservations(true);
    try {
      const data = await api.getLabVMReservations();
      setReservations(data.reservations || []);
    } catch {
      /* reservations may fail if Nexus is unreachable */
    } finally {
      setLoadingReservations(false);
    }
  }, []);

  useEffect(() => {
    fetchConfig();
    fetchCatalog();
    fetchReservations();
  }, [fetchConfig, fetchCatalog, fetchReservations]);

  // Pre-fill login username from config
  useEffect(() => {
    if (nexusConfig?.username && !loginUsername) {
      setLoginUsername(nexusConfig.username);
    }
  }, [nexusConfig, loginUsername]);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
      if (provisionPollRef.current) clearInterval(provisionPollRef.current);
      if (provisionSessionPollRef.current) clearInterval(provisionSessionPollRef.current);
    };
  }, []);

  const handleStartLogin = async () => {
    if (!loginUsername.trim() || !loginPassword) return;
    setLoginInProgress(true);
    setLoginStatus(null);
    try {
      const result = await api.startNexusLogin(loginUsername.trim(), loginPassword);
      setLoginSessionId(result.session_id);
      setLoginStatus(result);
      // Start polling for status updates
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const status = await api.getLoginStatus(result.session_id);
          setLoginStatus(status);
          if (status.status === "success" || status.status === "error") {
            if (pollRef.current) clearInterval(pollRef.current);
            pollRef.current = null;
            setLoginInProgress(false);
            if (status.status === "success") {
              // Refresh config, catalog, and reservations
              fetchConfig();
              fetchCatalog();
              fetchReservations();
            }
          }
        } catch {
          // Polling error, keep trying
        }
      }, 2000);
    } catch (err: unknown) {
      setLoginStatus({
        session_id: "",
        status: "error",
        mfa_number: "",
        mfa_type: "",
        error_message: err instanceof Error ? err.message : "Login request failed",
        token_saved: false,
        token_length: 0,
      });
      setLoginInProgress(false);
    }
  };

  const handleSaveToken = async () => {
    if (!tokenInput.trim()) return;
    setSavingToken(true);
    setTokenSaveMsg("");
    setVerifyResult(null);
    try {
      const result = await api.saveLabVMToken(tokenInput.trim());
      setTokenSaveMsg(result.message);
      // Refresh config to reflect new token status
      await fetchConfig();
      // Auto-verify after save
      await handleVerifyToken();
      // Refresh catalog and reservations now that we have a token
      fetchCatalog();
      fetchReservations();
    } catch (err: unknown) {
      setTokenSaveMsg(err instanceof Error ? err.message : "Failed to save token");
    } finally {
      setSavingToken(false);
    }
  };

  const handleVerifyToken = async () => {
    setVerifying(true);
    try {
      const result = await api.verifyLabVMToken();
      setVerifyResult(result);
    } catch (err: unknown) {
      setVerifyResult({
        valid: false,
        message: err instanceof Error ? err.message : "Verification failed",
        endpoints_tested: [],
      });
    } finally {
      setVerifying(false);
    }
  };

  // Stop provision status polling
  const stopProvisionPolling = useCallback(() => {
    if (provisionPollRef.current) {
      clearInterval(provisionPollRef.current);
      provisionPollRef.current = null;
    }
    setProvisionPolling(false);
  }, []);

  // Start polling VM status after provisioning
  const startProvisionPolling = useCallback((reservationId: string) => {
    stopProvisionPolling();
    setProvisionPolling(true);
    const TERMINAL_STATUSES = ["running", "active", "ready", "failed", "error", "terminated"];

    const poll = async () => {
      try {
        const status = await api.getLabVMStatus(reservationId);
        setProvisionLiveStatus(status);

        // Update provisionResult with live IP if it becomes available
        if (status.ip_address) {
          setProvisionResult(prev =>
            prev ? { ...prev, ip_address: status.ip_address, status: status.status } : prev
          );
        } else {
          setProvisionResult(prev =>
            prev ? { ...prev, status: status.status } : prev
          );
        }

        // Refresh reservations list to show updated status
        fetchReservations();

        // Stop polling once we reach a terminal status
        if (TERMINAL_STATUSES.includes(status.status.toLowerCase())) {
          if (provisionPollRef.current) {
            clearInterval(provisionPollRef.current);
            provisionPollRef.current = null;
          }
          setProvisionPolling(false);
        }
      } catch {
        // Don't stop polling on transient errors
      }
    };

    // First poll immediately
    poll();
    // Then every 30 seconds (matching run.sh / wait_for_vm_ready)
    provisionPollRef.current = setInterval(poll, 30_000);
  }, [stopProvisionPolling, fetchReservations]);

  // Stop provision session polling
  const stopProvisionSessionPolling = useCallback(() => {
    if (provisionSessionPollRef.current) {
      clearInterval(provisionSessionPollRef.current);
      provisionSessionPollRef.current = null;
    }
  }, []);

  // Start polling provision session status
  const startProvisionSessionPolling = useCallback((sessionId: string) => {
    stopProvisionSessionPolling();
    const TERMINAL_STATUSES = ["success", "error"];

    const poll = async () => {
      try {
        const status = await api.getProvisionStatus(sessionId);
        setProvisionStatus(status);

        if (status.status === "success") {
          stopProvisionSessionPolling();
          setProvisionState("success");
          setProvisionResult(prev => prev ? {
            ...prev,
            ip_address: status.ip_address || null,
            reservation_id: status.reservation_name || prev.reservation_id,
            machine_name: status.machine_name || prev.machine_name,
            image: status.image || prev.image,
            location: status.location || prev.location,
            status: "provisioned",
            message: status.message,
          } : null);
          fetchReservations();
          // Start VM status polling if IP not available yet
          if (!status.ip_address && status.reservation_name) {
            startProvisionPolling(status.reservation_name);
          }
        } else if (status.status === "error") {
          stopProvisionSessionPolling();
          setProvisionState("error");
          setError(status.error_message || status.message || "Provisioning failed");
        }

        if (TERMINAL_STATUSES.includes(status.status)) {
          stopProvisionSessionPolling();
        }
      } catch {
        // Keep polling on transient errors
      }
    };

    poll();
    provisionSessionPollRef.current = setInterval(poll, 5000);
  }, [stopProvisionSessionPolling, fetchReservations, startProvisionPolling]);

  const handleProvision = async () => {
    if (!form.owner_email) {
      setError("Owner email is required");
      return;
    }
    if (!loginUsername.trim() || !loginPassword) {
      setError("NTID credentials (username and password) are required for browser-based provisioning. Enter them in the 'Login with NTID' section above.");
      return;
    }
    setError("");
    setProvisionState("provisioning");
    setProvisionResult(null);
    setProvisionStatus(null);
    setProvisionSessionId("");
    setProvisionLiveStatus(null);
    stopProvisionPolling();
    stopProvisionSessionPolling();
    try {
      const result = await api.provisionLabVM({
        ...form,
        username: loginUsername.trim(),
        password: loginPassword,
      });
      setProvisionResult(result);
      if (result.session_id) {
        setProvisionSessionId(result.session_id);
        startProvisionSessionPolling(result.session_id);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Provisioning failed";
      setError(msg);
      setProvisionState("error");
    }
  };

  const handleCheckStatus = async () => {
    if (!checkStatusId) return;
    try {
      const status = await api.getLabVMStatus(checkStatusId);
      setStatusResult(status);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Status check failed";
      setError(msg);
    }
  };

  const handleDestroy = async (reservationId: string) => {
    try {
      await api.destroyLabVM(reservationId);
      fetchReservations();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Destroy failed";
      setError(msg);
    }
  };

  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    setCopied(label);
    setTimeout(() => setCopied(""), 2000);
  };

  const vmSizes = ["small", "medium", "large", "xlarge"];

  const tokenConfigured = nexusConfig?.token_configured ?? false;

  const loginStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      starting: "Starting browser...",
      okta_hop1: "Connecting to Dell Okta SSO...",
      okta_hop2: "Redirecting to myaccess.dell.com...",
      password: "Entering credentials...",
      mfa_required: "MFA approval required",
      redirecting: "Redirecting back to Nexus...",
      extracting: "Extracting bearer token...",
      success: "Login successful! Token saved.",
      error: "Login failed",
    };
    return labels[status] || status;
  };

  const provisionStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      starting: "Initializing browser automation...",
      logging_in: "Logging in via Okta SSO...",
      mfa_required: "MFA approval required",
      navigating: "Navigating Nexus portal...",
      filling_form: "Filling reservation form...",
      submitting: "Submitting reservation (waiting for provisioning)...",
      success: "VM provisioned successfully!",
      error: "Provisioning failed",
    };
    return labels[status] || status;
  };

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Server className="w-7 h-7 text-indigo-600" />
          LabVM Setup
        </h1>
        <p className="text-sm text-gray-500 mt-1">
          Reserve and manage development VMs via the{" "}
          <a
            href="https://nexus.cec.delllabs.net/infrastructure/infrastructure-management"
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-600 hover:underline"
          >
            Nexus Infrastructure Management
          </a>{" "}
          portal — directly from the onboarding dashboard.
        </p>
      </div>

      {/* Nexus Connection Status */}
      {loadingConfig ? (
        <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 flex items-center gap-3">
          <Loader2 className="w-5 h-5 text-gray-400 animate-spin" />
          <span className="text-sm text-gray-500">Loading Nexus configuration...</span>
        </div>
      ) : (
        <div className={`rounded-xl border p-4 flex items-start gap-3 ${
          tokenConfigured
            ? "bg-green-50 border-green-200"
            : "bg-amber-50 border-amber-200"
        }`}>
          {tokenConfigured ? (
            <Wifi className="w-5 h-5 text-green-600 shrink-0 mt-0.5" />
          ) : (
            <WifiOff className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          )}
          <div className="flex-1">
            <div className="flex items-center justify-between">
              <p className={`text-sm font-medium ${
                tokenConfigured ? "text-green-800" : "text-amber-800"
              }`}>
                {tokenConfigured
                  ? "Nexus API Connected"
                  : "Nexus API Not Configured"}
              </p>
              <div className="flex items-center gap-2">
                {tokenConfigured && (
                  <button
                    onClick={handleVerifyToken}
                    disabled={verifying}
                    className="inline-flex items-center gap-1 text-xs text-green-700 hover:text-green-900 transition-colors"
                  >
                    {verifying ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <Shield className="w-3 h-3" />
                    )}
                    Verify Token
                  </button>
                )}
                <button
                  onClick={() => setShowTokenSetup(!showTokenSetup)}
                  className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-1 rounded-lg transition-colors ${
                    tokenConfigured
                      ? "text-green-700 hover:bg-green-100"
                      : "text-amber-700 hover:bg-amber-100"
                  }`}
                >
                  <Key className="w-3 h-3" />
                  {tokenConfigured ? "Update Token" : "Setup Token"}
                  {showTokenSetup ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                </button>
              </div>
            </div>
            <p className={`text-xs mt-1 ${tokenConfigured ? "text-green-600" : "text-amber-600"}`}>
              {tokenConfigured
                ? `Token configured (${nexusConfig?.token_length} chars). Cloudify API: ${nexusConfig?.backoffice_url}`
                : "A Nexus bearer token is required to provision VMs. Use 'Login with NTID' or 'Setup Token' above to get started."}
            </p>

            {/* Verify result */}
            {verifyResult && (
              <div className={`mt-2 rounded-lg p-2 text-xs ${
                verifyResult.valid ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"
              }`}>
                <p className="font-medium">{verifyResult.message}</p>
                {verifyResult.endpoints_tested.length > 0 && (
                  <div className="mt-1 space-y-0.5">
                    {verifyResult.endpoints_tested.map((ep, i) => (
                      <div key={i} className="flex items-center gap-2">
                        <code className="bg-white/50 px-1 rounded">{ep.endpoint}</code>
                        <span className={
                          ep.result === "ok" ? "text-green-700" :
                          ep.result === "connection_error" ? "text-orange-700" :
                          "text-red-700"
                        }>
                          {ep.result === "ok" ? "OK" :
                           ep.result === "unauthorized" ? `${ep.status} Unauthorized` :
                           ep.result === "forbidden" ? `${ep.status} Forbidden` :
                           ep.result === "not_found" ? `${ep.status} Not Found` :
                           ep.result === "connection_error" ? "Connection Error" :
                           `${ep.status || ""} ${ep.result}`}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Token Setup (expandable) */}
      {showTokenSetup && (
        <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
          <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
            <Key className="w-5 h-5 text-indigo-600" />
            Nexus Authentication
          </h2>

          {/* Tab switcher */}
          <div className="flex border-b border-gray-200">
            <button
              onClick={() => setTokenTab("login")}
              className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
                tokenTab === "login"
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              <span className="inline-flex items-center gap-1.5">
                <LogIn className="w-4 h-4" />
                Login with NTID
              </span>
            </button>
            <button
              onClick={() => setTokenTab("manual")}
              className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
                tokenTab === "manual"
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              <span className="inline-flex items-center gap-1.5">
                <Key className="w-4 h-4" />
                Manual Token
              </span>
            </button>
          </div>

          {/* ── Tab: Login with NTID ── */}
          {tokenTab === "login" && (
            <div className="space-y-4">
              <div className="bg-blue-50 rounded-lg p-4 text-sm text-blue-800">
                <p className="font-medium mb-1">Automatic Okta SSO Login</p>
                <p className="text-xs text-blue-600">
                  Enter your Dell NTID credentials below. The system will automate the Okta SSO
                  login via a headless browser, handle MFA, and save the bearer token automatically.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    <span className="inline-flex items-center gap-1">
                      <User className="w-3.5 h-3.5" />
                      Dell NTID (Email)
                    </span>
                  </label>
                  <input
                    type="email"
                    value={loginUsername}
                    onChange={(e) => setLoginUsername(e.target.value)}
                    placeholder="First.Last@dell.com"
                    disabled={loginInProgress}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:opacity-50"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    <span className="inline-flex items-center gap-1">
                      <Lock className="w-3.5 h-3.5" />
                      Password
                    </span>
                  </label>
                  <input
                    type="password"
                    value={loginPassword}
                    onChange={(e) => setLoginPassword(e.target.value)}
                    placeholder="Your Dell NTID password"
                    disabled={loginInProgress}
                    onKeyDown={(e) => { if (e.key === "Enter") handleStartLogin(); }}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:opacity-50"
                  />
                </div>
              </div>

              <button
                onClick={handleStartLogin}
                disabled={loginInProgress || !loginUsername.trim() || !loginPassword}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {loginInProgress ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Logging in...
                  </>
                ) : (
                  <>
                    <LogIn className="w-4 h-4" />
                    Login via Okta SSO
                  </>
                )}
              </button>

              {/* Login progress / MFA / result */}
              {loginStatus && (
                <div className={`rounded-lg p-4 text-sm ${
                  loginStatus.status === "success"
                    ? "bg-green-50 border border-green-200"
                    : loginStatus.status === "error"
                    ? "bg-red-50 border border-red-200"
                    : loginStatus.status === "mfa_required"
                    ? "bg-amber-50 border border-amber-200"
                    : "bg-blue-50 border border-blue-200"
                }`}>
                  {/* Status line */}
                  <div className="flex items-center gap-2">
                    {loginStatus.status === "success" ? (
                      <CheckCircle2 className="w-5 h-5 text-green-600" />
                    ) : loginStatus.status === "error" ? (
                      <AlertCircle className="w-5 h-5 text-red-600" />
                    ) : loginStatus.status === "mfa_required" ? (
                      <Smartphone className="w-5 h-5 text-amber-600" />
                    ) : (
                      <Loader2 className="w-5 h-5 text-blue-600 animate-spin" />
                    )}
                    <span className={`font-medium ${
                      loginStatus.status === "success" ? "text-green-800" :
                      loginStatus.status === "error" ? "text-red-800" :
                      loginStatus.status === "mfa_required" ? "text-amber-800" :
                      "text-blue-800"
                    }`}>
                      {loginStatusLabel(loginStatus.status)}
                    </span>
                  </div>

                  {/* MFA prompt */}
                  {loginStatus.status === "mfa_required" && (
                    <div className="mt-3 space-y-2">
                      <div className="bg-white rounded-lg p-3 border border-amber-200">
                        <p className="text-amber-900 font-medium text-center">
                          Open Microsoft Authenticator on your phone
                        </p>
                        {loginStatus.mfa_number ? (
                          <div className="mt-2 text-center">
                            <p className="text-xs text-amber-600 mb-1">Enter this number:</p>
                            <span className="inline-block bg-amber-100 text-amber-900 text-3xl font-bold px-6 py-2 rounded-lg tracking-widest">
                              {loginStatus.mfa_number}
                            </span>
                          </div>
                        ) : (
                          <p className="text-amber-700 text-center mt-1 text-xs">
                            Approve the sign-in request in your Authenticator app
                          </p>
                        )}
                        <p className="text-xs text-amber-500 text-center mt-2">
                          Waiting for approval (up to 5 minutes)...
                        </p>
                      </div>
                    </div>
                  )}

                  {/* Error message */}
                  {loginStatus.status === "error" && loginStatus.error_message && (
                    <p className="mt-2 text-xs text-red-700">{loginStatus.error_message}</p>
                  )}

                  {/* Success details */}
                  {loginStatus.status === "success" && (
                    <p className="mt-2 text-xs text-green-700">
                      Bearer token ({loginStatus.token_length} chars) has been saved. You can now provision VMs.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ── Tab: Manual Token ── */}
          {tokenTab === "manual" && (
            <div className="space-y-4">
              <div className="bg-gray-50 rounded-lg p-4 text-sm text-gray-700 space-y-2">
                <p className="font-medium text-gray-900">How to get your Backstage Bearer token:</p>
                <ol className="list-decimal list-inside space-y-1.5 ml-1">
                  <li>
                    Open the{" "}
                    <a
                      href="https://nexus.cec.delllabs.net/infrastructure/infrastructure-management"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-indigo-600 hover:underline"
                    >
                      Nexus portal
                    </a>{" "}
                    in your browser and log in via Dell Okta SSO
                  </li>
                  <li>Open DevTools (<kbd className="bg-gray-200 px-1 rounded text-xs">F12</kbd>) and go to the <strong>Network</strong> tab</li>
                  <li>Navigate to <strong>Infrastructure Management</strong> or refresh the page (<kbd className="bg-gray-200 px-1 rounded text-xs">F5</kbd>)</li>
                  <li>
                    Filter requests by <code className="bg-gray-200 px-1 rounded text-xs">cloudify</code> or
                    look for requests to <code className="bg-gray-200 px-1 rounded text-xs">nexus.cec.delllabs.net/api/cloudify/</code>
                  </li>
                  <li>Click on any Cloudify request (e.g. <code className="bg-gray-200 px-1 rounded text-xs">/api/cloudify/deployments</code>), go to <strong>Headers</strong> tab</li>
                  <li>
                    Find the <code className="bg-gray-200 px-1 rounded text-xs">Authorization</code> header
                    and copy the value <strong>after</strong> &quot;Bearer &quot; (just the token string)
                  </li>
                  <li>Paste it below and click &quot;Save Token&quot;</li>
                </ol>
                <p className="text-xs text-gray-500 mt-2">
                  The Nexus portal uses Backstage with Okta SSO. The token authenticates against the
                  Cloudify orchestrator API at /api/cloudify/. Tokens typically expire after a few hours.
                </p>
              </div>

              <div className="space-y-3">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Bearer Token
                  </label>
                  <textarea
                    value={tokenInput}
                    onChange={(e) => setTokenInput(e.target.value)}
                    placeholder="eyJhbGciOiJSUzI1NiIsInR5cCI6Ikp..."
                    rows={3}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 resize-y"
                  />
                </div>

                <div className="flex items-center gap-3">
                  <button
                    onClick={handleSaveToken}
                    disabled={savingToken || !tokenInput.trim()}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                  >
                    {savingToken ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <Key className="w-4 h-4" />
                        Save Token
                      </>
                    )}
                  </button>

                  {tokenConfigured && (
                    <button
                      onClick={handleVerifyToken}
                      disabled={verifying}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 disabled:opacity-50 transition-colors"
                    >
                      {verifying ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Shield className="w-4 h-4" />
                      )}
                      Verify Current Token
                    </button>
                  )}
                </div>

                {tokenSaveMsg && (
                  <p className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-3 py-2">
                    {tokenSaveMsg}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Current config info (shown in both tabs) */}
          {nexusConfig && (
            <div className="border-t border-gray-100 pt-4">
              <h3 className="text-sm font-medium text-gray-700 flex items-center gap-1 mb-2">
                <Settings className="w-4 h-4" />
                Current Configuration
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-gray-600">
                <div>
                  <span className="font-medium text-gray-500">Nexus URL:</span>{" "}
                  <code className="bg-gray-100 px-1 rounded">{nexusConfig.nexus_url}</code>
                </div>
                <div>
                  <span className="font-medium text-gray-500">Cloudify API:</span>{" "}
                  <code className="bg-gray-100 px-1 rounded">{nexusConfig.backoffice_url}</code>
                </div>
                <div>
                  <span className="font-medium text-gray-500">Default Image:</span>{" "}
                  {nexusConfig.default_image || <span className="text-gray-400">not set</span>}
                </div>
                <div>
                  <span className="font-medium text-gray-500">Default Location:</span>{" "}
                  {nexusConfig.default_location || <span className="text-gray-400">not set</span>}
                </div>
                <div>
                  <span className="font-medium text-gray-500">Default Size:</span>{" "}
                  {nexusConfig.default_size}
                </div>
                <div>
                  <span className="font-medium text-gray-500">Default Group:</span>{" "}
                  {nexusConfig.default_group || <span className="text-gray-400">not set</span>}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Provision Form */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 mb-4">
          <Play className="w-5 h-5 text-green-600" />
          Create New VM Reservation
        </h2>

        {!tokenConfigured && (
          <div className="mb-4 bg-amber-50 border border-amber-200 rounded-lg p-3 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
            <div className="text-sm text-amber-700">
              <p className="font-medium">NTID credentials required</p>
              <p className="text-xs mt-0.5">
                VM provisioning uses browser automation (Playwright) because the Nexus Cloudify REST API
                requires full portal authentication. Enter your Dell NTID credentials in the
                &apos;Login with NTID&apos; section above — they will be reused for provisioning.
                {" "}Alternatively, use the{" "}
                <a
                  href="https://nexus.cec.delllabs.net/infrastructure/infrastructure-management"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-amber-800 underline"
                >
                  Nexus portal
                </a>{" "}
                directly.
              </p>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Owner Email <span className="text-red-500">*</span>
            </label>
            <input
              type="email"
              value={form.owner_email}
              onChange={(e) => setForm({ ...form, owner_email: e.target.value })}
              placeholder="your.name@dell.com"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Reservation Name
            </label>
            <input
              type="text"
              value={form.reservation_name}
              onChange={(e) => setForm({ ...form, reservation_name: e.target.value })}
              placeholder="Auto-generated if empty"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Machine Name
            </label>
            <input
              type="text"
              value={form.machine_name}
              onChange={(e) => setForm({ ...form, machine_name: e.target.value })}
              placeholder="Auto-generated if empty"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              VM Image
            </label>
            {catalog.length > 0 ? (
              <select
                value={form.vm_image}
                onChange={(e) => setForm({ ...form, vm_image: e.target.value })}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
              >
                <option value="">
                  Use default{nexusConfig?.default_image ? ` (${nexusConfig.default_image})` : ""}
                </option>
                {catalog.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name} {item.os_type ? `(${item.os_type})` : ""}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={form.vm_image}
                onChange={(e) => setForm({ ...form, vm_image: e.target.value })}
                placeholder={nexusConfig?.default_image || "e.g., Q1 26 MAR PUB Ubuntu 24.04"}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
              />
            )}
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              VM Size
            </label>
            <select
              value={form.vm_size}
              onChange={(e) => setForm({ ...form, vm_size: e.target.value })}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {vmSizes.map((size) => (
                <option key={size} value={size}>
                  {size.charAt(0).toUpperCase() + size.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Group Name
            </label>
            <input
              type="text"
              value={form.group_name}
              onChange={(e) => setForm({ ...form, group_name: e.target.value })}
              placeholder={nexusConfig?.default_group || "Default from .env"}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Location
            </label>
            <input
              type="text"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
              placeholder={nexusConfig?.default_location || "Default from .env"}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <div className="md:col-span-2">
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Description
            </label>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="VM for onboarding — auto-generated if empty"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
        </div>

        {error && (
          <div className="mt-4 bg-red-50 border border-red-200 rounded-lg p-3 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        <div className="mt-6 flex items-center gap-4">
          <button
            onClick={handleProvision}
            disabled={provisionState === "provisioning" || !loginUsername.trim() || !loginPassword}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {provisionState === "provisioning" ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Provisioning...
              </>
            ) : (
              <>
                <Play className="w-4 h-4" />
                Create VM Reservation
              </>
            )}
          </button>
          {(!loginUsername.trim() || !loginPassword) && (
            <span className="text-xs text-amber-600">
              Enter your Dell NTID credentials in the &apos;Login with NTID&apos; section first
            </span>
          )}

          <a
            href="https://nexus.cec.delllabs.net/infrastructure/infrastructure-management"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-indigo-600 transition-colors"
          >
            Open Nexus Portal <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      </div>

      {/* Provisioning Progress (session-based) */}
      {provisionState === "provisioning" && provisionStatus && (
        <div className={`rounded-xl border p-6 ${
          provisionStatus.status === "mfa_required"
            ? "bg-amber-50 border-amber-200"
            : "bg-blue-50 border-blue-200"
        }`}>
          <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
            {provisionStatus.status === "mfa_required" ? (
              <>
                <Smartphone className="w-5 h-5 text-amber-600" />
                <span className="text-amber-900">MFA Approval Required</span>
              </>
            ) : (
              <>
                <Loader2 className="w-5 h-5 text-blue-600 animate-spin" />
                <span className="text-blue-900">Provisioning in Progress</span>
              </>
            )}
          </h3>

          {/* Status line */}
          <div className="flex items-center gap-2 mb-3">
            {provisionStatus.status !== "mfa_required" && (
              <Loader2 className="w-4 h-4 text-blue-500 animate-spin" />
            )}
            <span className={`text-sm font-medium ${
              provisionStatus.status === "mfa_required" ? "text-amber-800" : "text-blue-800"
            }`}>
              {provisionStatusLabel(provisionStatus.status)}
            </span>
          </div>

          {/* MFA prompt */}
          {provisionStatus.status === "mfa_required" && (
            <div className="bg-white rounded-lg p-4 border border-amber-200 mb-3">
              <p className="text-amber-900 font-medium text-center">
                Open Microsoft Authenticator on your phone
              </p>
              {provisionStatus.mfa_number ? (
                <div className="mt-2 text-center">
                  <p className="text-xs text-amber-600 mb-1">Enter this number:</p>
                  <span className="inline-block bg-amber-100 text-amber-900 text-3xl font-bold px-6 py-2 rounded-lg tracking-widest">
                    {provisionStatus.mfa_number}
                  </span>
                </div>
              ) : (
                <p className="text-amber-700 text-center mt-1 text-xs">
                  Approve the sign-in request in your Authenticator app
                </p>
              )}
              <p className="text-xs text-amber-500 text-center mt-2">
                Waiting for approval (up to 5 minutes)...
              </p>
            </div>
          )}

          {/* Progress message */}
          {provisionStatus.message && provisionStatus.status !== "mfa_required" && (
            <p className="text-sm text-blue-700 mb-2">{provisionStatus.message}</p>
          )}

          <p className="text-xs text-gray-500">
            Browser automation typically takes 5-15 minutes. Do not close this page.
            {provisionSessionId && (
              <span className="ml-1 font-mono">Session: {provisionSessionId}</span>
            )}
          </p>
        </div>
      )}

      {/* Provision Result (success or error) */}
      {(provisionState === "success" || provisionState === "error") && provisionResult && (
        <div className={`rounded-xl border p-6 ${
          provisionState === "success"
            ? "bg-green-50 border-green-200"
            : "bg-red-50 border-red-200"
        }`}>
          <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
            {provisionState === "success" ? (
              <>
                <CheckCircle2 className="w-5 h-5 text-green-600" />
                <span className="text-green-900">VM Reservation Created</span>
              </>
            ) : (
              <>
                <AlertCircle className="w-5 h-5 text-red-600" />
                <span className="text-red-900">Provisioning Failed</span>
              </>
            )}
          </h3>

          {/* Live status polling indicator */}
          {provisionPolling && (
            <div className="flex items-center gap-2 mb-4 bg-blue-50 border border-blue-200 rounded-lg px-3 py-2">
              <Loader2 className="w-4 h-4 text-blue-600 animate-spin" />
              <span className="text-sm text-blue-800">
                Monitoring VM provisioning — checking status every 30 seconds...
              </span>
              {provisionLiveStatus && (
                <span className="text-xs font-mono text-blue-600 ml-auto">
                  {provisionLiveStatus.status}
                </span>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {provisionResult.reservation_id && (
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-gray-500">Reservation ID:</span>
                <code className="text-sm bg-white/60 px-2 py-0.5 rounded font-mono">{provisionResult.reservation_id}</code>
                <button onClick={() => copyToClipboard(provisionResult.reservation_id!, "resId")} className="p-1 hover:bg-white/50 rounded">
                  <Copy className={`w-3 h-3 ${copied === "resId" ? "text-green-600" : "text-gray-400"}`} />
                </button>
              </div>
            )}
            {provisionResult.ip_address ? (
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-gray-500">IP Address:</span>
                <code className="text-sm bg-white/60 px-2 py-0.5 rounded font-mono">{provisionResult.ip_address}</code>
                <button onClick={() => copyToClipboard(provisionResult.ip_address!, "ip")} className="p-1 hover:bg-white/50 rounded">
                  <Copy className={`w-3 h-3 ${copied === "ip" ? "text-green-600" : "text-gray-400"}`} />
                </button>
              </div>
            ) : provisionPolling ? (
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-gray-500">IP Address:</span>
                <span className="text-sm text-amber-600 flex items-center gap-1">
                  <Loader2 className="w-3 h-3 animate-spin" /> Waiting for IP assignment...
                </span>
              </div>
            ) : null}
            <div>
              <span className="text-xs font-medium text-gray-500">SSH User:</span>{" "}
              <code className="text-sm">{provisionResult.ssh_user}</code>
            </div>
            <div>
              <span className="text-xs font-medium text-gray-500">Image:</span>{" "}
              <span className="text-sm">{provisionResult.image || "default"}</span>
            </div>
            <div>
              <span className="text-xs font-medium text-gray-500">Size:</span>{" "}
              <span className="text-sm">{provisionResult.size}</span>
            </div>
            <div>
              <span className="text-xs font-medium text-gray-500">Location:</span>{" "}
              <span className="text-sm">{provisionResult.location || "default"}</span>
            </div>
          </div>

          {provisionResult.ip_address && (
            <div className="mt-4 bg-white/60 rounded-lg p-3">
              <p className="text-xs font-medium text-gray-500 mb-2">Quick Connect:</p>
              <div className="flex items-center gap-2">
                <code className="text-sm font-mono bg-gray-800 text-green-400 px-3 py-1.5 rounded">
                  ssh {provisionResult.ssh_user}@{provisionResult.ip_address}
                </code>
                <button
                  onClick={() => copyToClipboard(`ssh ${provisionResult.ssh_user}@${provisionResult.ip_address}`, "ssh")}
                  className="p-1.5 bg-gray-800 rounded hover:bg-gray-700 transition-colors"
                >
                  <Copy className={`w-3.5 h-3.5 ${copied === "ssh" ? "text-green-400" : "text-gray-400"}`} />
                </button>
              </div>
            </div>
          )}

          {/* VM Ready notification */}
          {provisionState === "success" && provisionResult.ip_address && (
            <div className="mt-4 flex items-center gap-2 bg-green-100 border border-green-300 rounded-lg px-3 py-2">
              <CheckCircle2 className="w-4 h-4 text-green-600" />
              <span className="text-sm text-green-800 font-medium">
                VM is ready! You can connect via SSH or use the web terminal below.
              </span>
            </div>
          )}

          {/* Error details */}
          {provisionState === "error" && provisionStatus?.error_message && (
            <p className="mt-3 text-sm text-red-700">{provisionStatus.error_message}</p>
          )}
        </div>
      )}

      {/* Connect to Existing VM */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
            <Terminal className="w-5 h-5 text-emerald-600" />
            Connect to Existing VM
          </h2>
          <button
            onClick={() => setShowExistingVM(!showExistingVM)}
            className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-indigo-600 transition-colors"
          >
            {showExistingVM ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            {showExistingVM ? "Collapse" : "Expand"}
          </button>
        </div>

        <p className="text-sm text-gray-500 mb-3">
          Already have a VM from the{" "}
          <a href="https://nexus.cec.delllabs.net/infrastructure/infrastructure-management" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">
            Nexus portal
          </a>
          ? Enter your VM details to connect directly from your browser or get quick-connect commands.
        </p>

        {showExistingVM && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  VM IP Address
                </label>
                <input
                  type="text"
                  value={existingVMIp}
                  onChange={(e) => setExistingVMIp(e.target.value)}
                  placeholder="e.g., 10.x.x.x"
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  SSH Username
                </label>
                <input
                  type="text"
                  value={existingVMUser}
                  onChange={(e) => setExistingVMUser(e.target.value)}
                  placeholder="ubuntu"
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
                <p className="text-xs text-gray-400 mt-1">
                  ubuntu for Ubuntu images, root for OpenSUSE/SLES
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  SSH Password
                </label>
                <input
                  type="password"
                  value={existingVMPassword}
                  onChange={(e) => setExistingVMPassword(e.target.value)}
                  placeholder="VM password"
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
                <p className="text-xs text-gray-400 mt-1">
                  Required for web terminal connection
                </p>
              </div>
            </div>

            {existingVMIp && (
              <>
                {/* Open Terminal Button */}
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => setShowSSHTerminal(true)}
                    disabled={!existingVMPassword || showSSHTerminal}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                  >
                    <PlugZap className="w-4 h-4" />
                    {showSSHTerminal ? "Terminal Open" : "Open Web Terminal"}
                  </button>
                  {showSSHTerminal && (
                    <button
                      onClick={() => setShowSSHTerminal(false)}
                      className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium text-red-600 bg-red-50 hover:bg-red-100 transition-colors"
                    >
                      <X className="w-4 h-4" />
                      Close Terminal
                    </button>
                  )}
                  {!existingVMPassword && (
                    <span className="text-xs text-amber-600">Enter password to enable web terminal</span>
                  )}
                </div>

                {/* SSH Terminal */}
                {showSSHTerminal && existingVMPassword && (
                  <Suspense
                    fallback={
                      <div className="flex items-center gap-2 text-sm text-gray-400 py-8 justify-center bg-gray-900 rounded-lg">
                        <Loader2 className="w-4 h-4 animate-spin" /> Loading terminal...
                      </div>
                    }
                  >
                    <SSHTerminal
                      host={existingVMIp}
                      username={existingVMUser}
                      password={existingVMPassword}
                      onDisconnect={() => {
                        // Keep terminal visible so user can see the disconnect message
                      }}
                    />
                  </Suspense>
                )}

                {/* Connection Commands */}
                <div className="bg-gray-50 rounded-lg p-4 space-y-3">
                  <p className="text-sm font-medium text-gray-700">Connection Commands:</p>

                  <div className="space-y-2">
                    <div>
                      <p className="text-xs text-gray-500 mb-1">SSH Connect:</p>
                      <div className="flex items-center gap-2">
                        <code className="text-sm font-mono bg-gray-800 text-green-400 px-3 py-1.5 rounded flex-1">
                          ssh {existingVMUser}@{existingVMIp}
                        </code>
                        <button
                          onClick={() => copyToClipboard(`ssh ${existingVMUser}@${existingVMIp}`, "existSSH")}
                          className="p-1.5 bg-gray-800 rounded hover:bg-gray-700 transition-colors"
                        >
                          <Copy className={`w-3.5 h-3.5 ${copied === "existSSH" ? "text-green-400" : "text-gray-400"}`} />
                        </button>
                      </div>
                    </div>

                    <div>
                      <p className="text-xs text-gray-500 mb-1">VS Code Remote SSH:</p>
                      <div className="flex items-center gap-2">
                        <code className="text-sm font-mono bg-gray-800 text-blue-400 px-3 py-1.5 rounded flex-1">
                          code --remote ssh-remote+{existingVMUser}@{existingVMIp} /home/{existingVMUser}
                        </code>
                        <button
                          onClick={() => copyToClipboard(`code --remote ssh-remote+${existingVMUser}@${existingVMIp} /home/${existingVMUser}`, "existVSC")}
                          className="p-1.5 bg-gray-800 rounded hover:bg-gray-700 transition-colors"
                        >
                          <Copy className={`w-3.5 h-3.5 ${copied === "existVSC" ? "text-green-400" : "text-gray-400"}`} />
                        </button>
                      </div>
                    </div>

                    <div>
                      <p className="text-xs text-gray-500 mb-1">Automated Setup (from project root):</p>
                      <div className="flex items-center gap-2">
                        <code className="text-sm font-mono bg-gray-800 text-yellow-400 px-3 py-1.5 rounded flex-1">
                          ./run.sh
                        </code>
                        <button
                          onClick={() => copyToClipboard("./run.sh", "existRun")}
                          className="p-1.5 bg-gray-800 rounded hover:bg-gray-700 transition-colors"
                        >
                          <Copy className={`w-3.5 h-3.5 ${copied === "existRun" ? "text-green-400" : "text-gray-400"}`} />
                        </button>
                      </div>
                      <p className="text-xs text-gray-400 mt-1">
                        Choose Option 1 and enter your VM IP. Installs Python, Java 21, Go, Docker, kubectl, and more.
                      </p>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Check VM Status */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 mb-4">
          <RefreshCw className="w-5 h-5 text-blue-600" />
          Check VM Status
        </h2>
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Reservation ID
            </label>
            <input
              type="text"
              value={checkStatusId}
              onChange={(e) => setCheckStatusId(e.target.value)}
              placeholder="Enter reservation ID"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
          <button
            onClick={handleCheckStatus}
            disabled={!checkStatusId || !tokenConfigured}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
            Check Status
          </button>
        </div>

        {statusResult && (
          <div className="mt-4 bg-gray-50 rounded-lg p-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <span className="text-xs font-medium text-gray-500">Reservation:</span>{" "}
                <code className="text-sm font-mono">{statusResult.reservation_id}</code>
              </div>
              <div>
                <span className="text-xs font-medium text-gray-500">Status:</span>{" "}
                <span className="text-sm font-semibold">{statusResult.status}</span>
              </div>
              {statusResult.ip_address && (
                <div>
                  <span className="text-xs font-medium text-gray-500">IP:</span>{" "}
                  <code className="text-sm font-mono">{statusResult.ip_address}</code>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Existing Reservations */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
            <Monitor className="w-5 h-5 text-purple-600" />
            Existing Reservations
          </h2>
          <button
            onClick={fetchReservations}
            disabled={loadingReservations}
            className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-indigo-600 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingReservations ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        {loadingReservations ? (
          <div className="flex items-center gap-2 text-sm text-gray-400 py-4">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading reservations...
          </div>
        ) : reservations.length === 0 ? (
          <p className="text-sm text-gray-400 py-2">
            {tokenConfigured
              ? "No reservations found. Create one above or check the Nexus portal."
              : "Configure your bearer token to view existing reservations."}
          </p>
        ) : (
          <div className="space-y-3">
            {reservations.map((res, idx) => (
              <div key={idx} className="flex items-center gap-4 bg-gray-50 rounded-lg p-3 border border-gray-100">
                <Server className="w-5 h-5 text-gray-400 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900 truncate">
                    {String(res.reservation_name || res.reservation_id || `Reservation ${idx + 1}`)}
                  </p>
                  <p className="text-xs text-gray-500">
                    {res.ip_address ? `IP: ${res.ip_address}` : "IP pending"} |{" "}
                    Status: {String(res.status || "unknown")}
                  </p>
                </div>
                {typeof res.reservation_id === "string" && res.reservation_id && (
                  <button
                    onClick={() => handleDestroy(res.reservation_id as string)}
                    className="p-1.5 text-red-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
                    title="Destroy reservation"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Post-Setup Guide */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 mb-4">
          <Terminal className="w-5 h-5 text-green-600" />
          After VM is Ready
        </h2>
        <ol className="space-y-2">
          {[
            "SSH into your VM: ssh ubuntu@<vm-ip> (or root@ for OpenSUSE images)",
            "Change the default password on first login",
            "Or use automated setup: ./run.sh → Option 1: Connect to existing VM",
            "Follow Developer Machine Setup: https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196",
            "Install Docker, Go, Java, Node.js, kubectl, and other dev tools",
            "Clone your team's repository and run make compile-local to verify",
            "Connect VS Code: Ctrl+Shift+P → Remote-SSH: Connect to Host",
          ].map((step, i) => (
            <li key={i} className="flex items-start gap-3">
              <CheckCircle2 className="w-4 h-4 text-green-500 shrink-0 mt-0.5" />
              <span className="text-sm text-gray-700">{step}</span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
