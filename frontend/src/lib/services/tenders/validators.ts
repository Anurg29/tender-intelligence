/**
 * Shared client-side form validators for Indian business & procurement profiles.
 * Unicode-safe for English & Devanagari (Marathi) names.
 */

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const MOBILE_RE = /^[6-9]\d{9}$/;
const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const UDYAM_RE = /^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/;
const NAME_RE = /^[\p{L}\p{M}\s.'-]+$/u;

export function normalizeIndianMobile(value: string): string {
  const digits = value.replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("91")) return digits.slice(2);
  if (digits.length === 11 && digits.startsWith("0")) return digits.slice(1);
  return digits;
}

export function validateFullName(value: string, label = "Full name"): string | null {
  const trimmed = value.trim();
  if (!trimmed) return `${label} is required.`;
  if (trimmed.length < 2) return `${label} must be at least 2 characters.`;
  if (trimmed.length > 100) return `${label} must be under 100 characters.`;
  if (!NAME_RE.test(trimmed)) return `${label} should contain only letters and spaces.`;
  return null;
}

export function validateEmail(value: string, { required = true } = {}): string | null {
  const trimmed = value.trim();
  if (!trimmed) return required ? "Email address is required." : null;
  if (!EMAIL_RE.test(trimmed)) return "Please enter a valid email address (e.g. owner@company.in).";
  return null;
}

export function validateIndianMobile(value: string, { required = false } = {}): string | null {
  const trimmed = value.trim();
  if (!trimmed) return required ? "Mobile number is required." : null;
  const normalized = normalizeIndianMobile(trimmed);
  if (!MOBILE_RE.test(normalized)) {
    return "Enter a valid 10-digit Indian mobile number starting with 6–9.";
  }
  return null;
}

export function validatePan(value: string, { required = false } = {}): string | null {
  const clean = value.trim().toUpperCase();
  if (!clean) return required ? "PAN number is required." : null;
  if (!PAN_RE.test(clean)) return "Enter a valid 10-character PAN (e.g. ABCDE1234F).";
  return null;
}

export function validateGstin(value: string, { required = false } = {}): string | null {
  const clean = value.trim().toUpperCase();
  if (!clean) return required ? "GSTIN is required." : null;
  if (!GSTIN_RE.test(clean)) {
    return "Enter a valid 15-character GSTIN (e.g. 27ABCDE1234F1Z5).";
  }
  return null;
}

export function validateUdyam(value: string, { required = false } = {}): string | null {
  const clean = value.trim().toUpperCase();
  if (!clean) return required ? "Udyam number is required." : null;
  if (!UDYAM_RE.test(clean)) {
    return "Enter a valid Udyam number (e.g. UDYAM-MH-26-0012345).";
  }
  return null;
}

export function validatePassword(value: string, { minLength = 8 } = {}): string | null {
  if (!value) return "Password is required.";
  if (value.length < minLength) return `Password must be at least ${minLength} characters.`;
  return null;
}

export function validatePositiveNumber(
  value: number | null | undefined,
  label: string,
): string | null {
  if (value == null || Number.isNaN(value)) return null;
  if (value < 0) return `${label} cannot be negative.`;
  return null;
}

export function validateUserProfileForm(form: {
  full_name?: string | null;
  phone_number?: string | null;
}): string | null {
  return (
    validateFullName(form.full_name ?? "", "Full name") ||
    validateIndianMobile(form.phone_number ?? "", { required: false })
  );
}

export function validateCompanyVaultForm(form: {
  name?: string | null;
  gst_number?: string | null;
  pan_number?: string | null;
  udyam_number?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  signatory_name?: string | null;
  annual_turnover_inr?: number | null;
  max_emd_inr?: number | null;
}): string | null {
  if (!form.name || form.name.trim().length < 2) {
    return "Organization name must be at least 2 characters.";
  }
  return (
    validateGstin(form.gst_number ?? "", { required: false }) ||
    validatePan(form.pan_number ?? "", { required: false }) ||
    validateUdyam(form.udyam_number ?? "", { required: false }) ||
    validateEmail(form.contact_email ?? "", { required: false }) ||
    validateIndianMobile(form.contact_phone ?? "", { required: false }) ||
    (form.signatory_name?.trim()
      ? validateFullName(form.signatory_name, "Authorized signatory name")
      : null) ||
    validatePositiveNumber(form.annual_turnover_inr, "Annual turnover") ||
    validatePositiveNumber(form.max_emd_inr, "Maximum EMD")
  );
}
