export const createPdfIngestFormData = (
  file: File,
  domain: string,
  topic: string,
): FormData => {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("replaces_source", file.name);
  formData.append("domain", domain);
  formData.append("topic", topic);
  return formData;
};
