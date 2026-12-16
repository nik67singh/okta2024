import { useState, useEffect, useCallback } from "react";
import { API_ENDPOINTS } from "@/lib/api-config";
import { toast } from "@/components/ui/toast";
import type { Skill } from "../types";

export function useSkills() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<Error | null>(null);

  const fetchSkills = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(API_ENDPOINTS.skills);
      if (!response.ok) {
        throw new Error(
          `Failed to fetch coworker skills: ${response.statusText}`,
        );
      }
      const data = await response.json();
      setSkills(data);
    } catch (e) {
      setError(
        e instanceof Error
          ? e
          : new Error(
              "An unknown error occurred while fetching coworker skills",
            ),
      );
      toast.error("Failed to fetch coworker skills", {
        description:
          e instanceof Error
            ? e.message
            : "An unknown error occurred while fetching coworker skills",
        richColors: true,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSkills();
  }, [fetchSkills]);

  const createSkill = async (skillData: Partial<Skill>): Promise<boolean> => {
    try {
      const response = await fetch(API_ENDPOINTS.skills, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(skillData),
      });
      if (!response.ok) throw new Error(`Failed: ${response.statusText}`);
      await fetchSkills();
      toast.success("Coworker Skill created successfully", {
        richColors: true,
      });
      return true;
    } catch (e) {
      toast.error("Failed to create coworker skill", {
        description: e instanceof Error ? e.message : "Unknown error",
        richColors: true,
      });
      return false;
    }
  };

  return {
    skills,
    loading,
    error,
    refreshSkills: fetchSkills,
    createSkill,
  };
}
