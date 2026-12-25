export type InfoDoc = { title: string; sections: { title: string; text: string[] }[] };

export type InfoContent = {
  /** Shown above the legal pages until a lawyer has approved them. */
  draft: string;
  contactTitle: string;
  contactText: string;
  contactMissing: string;
  help: InfoDoc;
  terms: InfoDoc;
  refunds: InfoDoc;
  privacy: InfoDoc;
};
