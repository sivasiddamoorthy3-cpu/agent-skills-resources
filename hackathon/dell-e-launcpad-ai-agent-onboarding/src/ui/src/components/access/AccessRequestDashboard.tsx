import { useState, useEffect, useCallback } from "react";
import { Rocket, Zap, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import type { SNService, SNAccessRequest } from "@/types";
import ServiceTile from "./ServiceTile";
import ConfirmationDialog from "./ConfirmationDialog";
import RequestAllDialog from "./RequestAllDialog";
import RequestStatusCard from "./RequestStatusCard";

export default function AccessRequestDashboard() {
  const [services, setServices] = useState<SNService[]>([]);
  const [requests, setRequests] = useState<SNAccessRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [selectedService, setSelectedService] = useState<SNService | null>(null);
  const [showRequestAll, setShowRequestAll] = useState(false);
  const [error, setError] = useState("");
  const [requesterId] = useState(() => "new-hire-001");

  const fetchData = useCallback(async () => {
    try {
      const [servicesData, requestsData] = await Promise.all([
        api.getServicesCatalog(requesterId),
        api.getAccessRequests(requesterId),
      ]);
      setServices(servicesData);
      setRequests(requestsData);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to load data";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [requesterId]);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 30000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const handleRequestAccess = async () => {
    if (!selectedService) return;
    setSubmitting(true);
    setError("");
    try {
      await api.submitAccessRequest(requesterId, selectedService.id);
      setSelectedService(null);
      await fetchData();
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Request failed";
      setError(message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestAll = async (serviceIds: number[]) => {
    setSubmitting(true);
    setError("");
    try {
      await api.submitBulkAccessRequest(requesterId, serviceIds);
      setShowRequestAll(false);
      await fetchData();
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Bulk request failed";
      setError(message);
    } finally {
      setSubmitting(false);
    }
  };

  const getRequestForService = (serviceId: number): SNAccessRequest | undefined => {
    return requests.find(
      (r) => r.service_id === serviceId &&
        (r.status === "requested" || r.status === "in_progress")
    );
  };

  const hasAvailableServices = services.some((s) => !s.has_pending_request);

  if (loading) {
    return (
      <div className="p-8 flex items-center justify-center">
        <div className="text-gray-500 flex items-center gap-2">
          <RefreshCw className="w-4 h-4 animate-spin" />
          Loading services...
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-8">
      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm">
          {error}
          <button onClick={() => setError("")} className="ml-2 underline">dismiss</button>
        </div>
      )}

      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <div className="bg-indigo-600 rounded-lg p-2">
              <Rocket className="w-5 h-5 text-white" />
            </div>
            Access Launchpad
          </h1>
          <p className="text-gray-500 mt-1">
            Request ServiceNow access for your tools — one click, zero typing
          </p>
        </div>
        {hasAvailableServices && (
          <button
            onClick={() => setShowRequestAll(true)}
            className="flex items-center gap-2 bg-indigo-600 text-white px-5 py-2.5 rounded-lg font-medium hover:bg-indigo-700 transition shadow-sm"
          >
            <Zap className="w-4 h-4" />
            Request All Access
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {services.map((service) => (
          <ServiceTile
            key={service.id}
            service={service}
            userRequest={getRequestForService(service.id)}
            onRequestAccess={(s) => setSelectedService(s)}
          />
        ))}
      </div>

      {requests.length > 0 && (
        <div>
          <h2 className="text-xl font-bold text-gray-900 mb-4">Request Status</h2>
          <div className="space-y-3">
            {requests.map((req) => (
              <RequestStatusCard key={req.id} request={req} />
            ))}
          </div>
        </div>
      )}

      {selectedService && (
        <ConfirmationDialog
          service={selectedService}
          loading={submitting}
          onConfirm={handleRequestAccess}
          onCancel={() => setSelectedService(null)}
        />
      )}

      {showRequestAll && (
        <RequestAllDialog
          services={services}
          loading={submitting}
          onConfirm={handleRequestAll}
          onCancel={() => setShowRequestAll(false)}
        />
      )}
    </div>
  );
}
