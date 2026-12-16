"use client";

import { useParams } from "next/navigation";
import { DataSourceDocuments } from "@/features/udp-rag/components/data-source-documents";

export default function DataSourceDocumentsPage() {
  const { id } = useParams<{ id: string }>();
  return <DataSourceDocuments dataSourceId={id} />;
}
