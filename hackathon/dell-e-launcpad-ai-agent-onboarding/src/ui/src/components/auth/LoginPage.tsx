import { useState } from "react";
import { Rocket, LogIn, User, Mail, Shield } from "lucide-react";
import { useAuthStore } from "@/stores";

type UserRole = "new_hire" | "manager" | "admin";

const roles: { value: UserRole; label: string; description: string }[] = [
  {
    value: "new_hire",
    label: "New Hire",
    description: "I am a new employee starting my onboarding journey",
  },
  {
    value: "manager",
    label: "Manager",
    description: "I manage a team and approve access requests",
  },
  {
    value: "admin",
    label: "IT Admin",
    description: "I manage system configuration and entitlements",
  },
];

export default function LoginPage() {
  const setEmail = useAuthStore((s) => s.setEmail);
  const setRole = useAuthStore((s) => s.setRole);

  const [emailInput, setEmailInput] = useState("");
  const [selectedRole, setSelectedRole] = useState<UserRole>("new_hire");
  const [error, setError] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = emailInput.trim();
    if (!trimmed) {
      setError("Please enter your Dell email address.");
      return;
    }
    if (!trimmed.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    setEmail(trimmed);
    setRole(selectedRole);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-indigo-50 via-white to-violet-50 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        {/* Logo / Branding */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-indigo-600 text-white mb-4">
            <Rocket className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">
            LaunchPad
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            AI-Powered Employee Onboarding
          </p>
        </div>

        {/* Login Card */}
        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-2xl border border-gray-200 shadow-lg p-8 space-y-6"
        >
          <div>
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
              <LogIn className="w-5 h-5 text-indigo-600" />
              Sign In
            </h2>
            <p className="text-sm text-gray-500 mt-1">
              Enter your Dell credentials to access LaunchPad.
            </p>
          </div>

          {/* Email */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1.5">
              <span className="flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5" />
                Dell Email
              </span>
            </label>
            <input
              type="email"
              value={emailInput}
              onChange={(e) => {
                setEmailInput(e.target.value);
                setError("");
              }}
              placeholder="your.name@dell.com"
              autoFocus
              className="w-full border border-gray-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-shadow"
            />
          </div>

          {/* Role Selector */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1.5">
              <span className="flex items-center gap-1.5">
                <Shield className="w-3.5 h-3.5" />
                Role
              </span>
            </label>
            <div className="space-y-2">
              {roles.map((r) => (
                <label
                  key={r.value}
                  className={`flex items-start gap-3 rounded-lg border p-3 cursor-pointer transition-all ${
                    selectedRole === r.value
                      ? "border-indigo-500 bg-indigo-50 ring-1 ring-indigo-500"
                      : "border-gray-200 hover:border-gray-300"
                  }`}
                >
                  <input
                    type="radio"
                    name="role"
                    value={r.value}
                    checked={selectedRole === r.value}
                    onChange={() => setSelectedRole(r.value)}
                    className="mt-0.5 text-indigo-600 focus:ring-indigo-500"
                  />
                  <div>
                    <p className="text-sm font-medium text-gray-900">
                      {r.label}
                    </p>
                    <p className="text-xs text-gray-500">{r.description}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          {/* Error */}
          {error && (
            <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          {/* Submit */}
          <button
            type="submit"
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500 transition-colors shadow-sm"
          >
            <User className="w-4 h-4" />
            Continue to LaunchPad
          </button>

          {/* Access Details Info */}
          <div className="border-t border-gray-100 pt-4">
            <p className="text-xs text-gray-400 text-center">
              Use your Dell NTID email to sign in. Contact your manager or IT
              Admin if you need help with access.
            </p>
            <div className="flex items-center justify-center gap-4 mt-3 text-xs">
              <a
                href="https://dell.service-now.com/"
                target="_blank"
                rel="noopener noreferrer"
                className="text-indigo-600 hover:underline"
              >
                My IT Help
              </a>
              <span className="text-gray-300">|</span>
              <a
                href="https://dell.identitynow.com"
                target="_blank"
                rel="noopener noreferrer"
                className="text-indigo-600 hover:underline"
              >
                Identity Now
              </a>
              <span className="text-gray-300">|</span>
              <a
                href="https://emcesm.service-now.com"
                target="_blank"
                rel="noopener noreferrer"
                className="text-indigo-600 hover:underline"
              >
                ServiceNow
              </a>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
