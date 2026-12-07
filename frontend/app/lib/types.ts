export type SectionPoint = {
  index: number;
  text: string;
  type: "BAB" | "BACK_MATTER";
  confidence: "tinggi" | "sedang" | "RENDAH" | "manual";
};

export type DocumentParagraph = {
  index: number;
  toc_index?: number | null;
  text: string;
  display_text?: string;
  style: string;
};

export type TOCHeading = {
  index?: number | null;
  text: string;
  level: number;
  type?: string;
  manual?: boolean;
};

export type DetectResponse = {
  file_id: string;
  section_points: SectionPoint[];
  available_paragraphs?: DocumentParagraph[];
  toc_headings?: TOCHeading[];
  toc_detected_count?: number;
};

export type SummaryItem = {
  label: string;
  format: string;
};

export type Step = "upload" | "review" | "done";

export type TransferFile = {
  name: string;
  bytes: Uint8Array;
  pages: number;
};
