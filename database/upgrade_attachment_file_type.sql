-- Existing databases: allow full MIME types such as XLSX and DOCX.
ALTER TABLE public.attachments
    ALTER COLUMN file_type TYPE VARCHAR(255);
