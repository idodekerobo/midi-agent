/**
 * ABC Music Notation Validation
 *
 * Validates ABC notation strings for required headers and body content.
 * Reference: https://abcnotation.com/wiki/abc:standard:v2.1
 */

export type RequiredHeader = "X" | "T" | "M" | "L" | "Q" | "K";

export interface HeaderValidation {
  present: boolean;
  label: string;
  description: string;
}

export interface ABCValidationResult {
  headers: Record<RequiredHeader, HeaderValidation>;
  hasNotes: boolean;
  isEmpty: boolean;
  /** true when ABC is non-empty and all required headers are present and notes exist */
  isValid: boolean;
  /** non-blocking warnings list */
  warnings: string[];
}

const REQUIRED_HEADER_META: Record<RequiredHeader, { label: string; description: string }> = {
  X: { label: "X: (Reference)", description: "Reference/tune number" },
  T: { label: "T: (Title)", description: "Tune title" },
  M: { label: "M: (Meter)", description: "Time signature, e.g. 4/4" },
  L: { label: "L: (Length)", description: "Default note length, e.g. 1/8" },
  Q: { label: "Q: (Tempo)", description: "Tempo, e.g. 1/4=120" },
  K: { label: "K: (Key)", description: "Key signature, e.g. Cmaj" },
};

/**
 * Parse header fields from ABC text.
 * Returns a set of header letters that are present.
 */
export function parseHeaders(abc: string): Set<string> {
  const found = new Set<string>();
  for (const line of abc.split("\n")) {
    const trimmed = line.trim();
    // Header lines: single uppercase letter followed by colon at start of line
    const match = trimmed.match(/^([A-Za-z]):\s*/);
    if (match) {
      found.add(match[1].toUpperCase());
    }
  }
  return found;
}

/**
 * Detect whether the ABC body contains at least one note token.
 *
 * ABC notes are letters A-G (upper or lower case), z (rest), or digits for note duration.
 * We look for standalone note characters not part of a header line.
 */
export function hasNoteTokens(abc: string): boolean {
  const lines = abc.split("\n");
  let pastK = false;
  for (const line of lines) {
    const trimmed = line.trim();
    // Skip empty lines and comment lines
    if (!trimmed || trimmed.startsWith("%")) continue;
    // After the K: header we're in the body
    if (/^K:/i.test(trimmed)) {
      pastK = true;
      continue;
    }
    // Header lines — skip them
    if (/^[A-Za-z]:\s*/.test(trimmed) && !pastK) continue;
    // If we're in the body, look for note tokens
    if (pastK || !(/^[A-Za-z]:\s*/.test(trimmed))) {
      // Note pattern: A-G or a-g (pitch letters) or z (rest)
      if (/[A-Ga-gz]/.test(trimmed)) {
        return true;
      }
    }
  }
  // Fallback: just look for note-like chars if K: not found
  if (!pastK) {
    return /[A-Ga-gz]/.test(abc);
  }
  return false;
}

/**
 * Main validation function.
 */
export function validateABC(abc: string): ABCValidationResult {
  const isEmpty = abc.trim().length === 0;

  const foundHeaders = parseHeaders(abc);

  const headers = {} as Record<RequiredHeader, HeaderValidation>;
  for (const key of Object.keys(REQUIRED_HEADER_META) as RequiredHeader[]) {
    headers[key] = {
      present: foundHeaders.has(key),
      label: REQUIRED_HEADER_META[key].label,
      description: REQUIRED_HEADER_META[key].description,
    };
  }

  const hasNotes = isEmpty ? false : hasNoteTokens(abc);

  const missingHeaders = (Object.keys(headers) as RequiredHeader[]).filter(
    (k) => !headers[k].present
  );

  const warnings: string[] = [];
  if (!isEmpty && missingHeaders.length > 0) {
    warnings.push(`Missing required headers: ${missingHeaders.join(", ")}`);
  }
  if (!isEmpty && !hasNotes) {
    warnings.push("No note tokens found in the body.");
  }

  const isValid =
    !isEmpty &&
    missingHeaders.length === 0 &&
    hasNotes;

  return { headers, hasNotes, isEmpty, isValid, warnings };
}

/** A starter ABC template to pre-populate an empty editor */
export const ABC_STARTER_TEMPLATE = `X:1
T:My Tune
M:4/4
L:1/8
Q:1/4=120
K:C
|: CDEF GABC' | c'BAG FEDC :|
`;
