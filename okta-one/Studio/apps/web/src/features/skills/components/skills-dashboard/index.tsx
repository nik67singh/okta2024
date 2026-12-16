"use client";

import { useState, useMemo, type ComponentProps } from "react";
import { useRouter } from "next/navigation";
import { Plus, Search, Sparkles, RefreshCw, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SkillCard } from "../skill-card";
import { apiClient } from "@/lib/apiClient";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import type { SkillResponse } from "@/lib/apiClient";
import { legacySkillsDashboardTranslations as text } from "./translations";
import { parseSkillStatus } from "../../skill-status";

type StatusFilter = "all" | "ready" | "draft" | "pending";
type OwnerFilter = "all" | "mine";
type CategoryFilter = string; // "all" or a category_name
type SkillCardSkill = ComponentProps<typeof SkillCard>["skill"];

export function SkillsDashboard() {
  const router = useRouter();
  const {
    data: skillList = [],
    isLoading: loading,
    refetch: refreshSkills,
  } = apiClient.skills.useList();
  const skills = skillList as SkillResponse[];

  useAuthContext();
  const { canUsePolicy, isSuperAdmin, owns } = useCapabilityContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [ownerFilter, setOwnerFilter] = useState<OwnerFilter>("all");
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>("all");
  const [refreshing, setRefreshing] = useState(false);

  // Count skills by status for the dropdown label
  const statusCounts = useMemo(() => {
    const counts = { ready: 0, draft: 0, pending: 0 };
    skills.forEach((s) => {
      const st = parseSkillStatus(s);
      if (st === "active" || st === "staging") counts.ready++;
      else if (st === "draft") counts.draft++;
      else if (st === "pending") counts.pending++;
    });
    return counts;
  }, [skills]);

  // Unique category names for filter dropdown
  const categories = useMemo(() => {
    const names = new Set<string>();
    skills.forEach((s) => {
      const coworker = s.category_display_name ?? s.category_name;
      if (coworker) names.add(coworker);
    });
    return Array.from(names).sort();
  }, [skills]);

  const filteredSkills = useMemo(() => {
    return skills.filter((skill) => {
      // Search
      const q = search.toLowerCase();
      const matchesSearch =
        !q ||
        skill.skill_name.toLowerCase().includes(q) ||
        skill.skill_description.toLowerCase().includes(q) ||
        (skill.category_display_name ?? skill.category_name ?? "")
          .toLowerCase()
          .includes(q);

      // Status filter
      let matchesStatus = true;
      const currentStatus = parseSkillStatus(skill);
      if (statusFilter === "ready") {
        matchesStatus =
          currentStatus === "active" || currentStatus === "staging";
      } else if (statusFilter === "draft") {
        matchesStatus = currentStatus === "draft";
      } else if (statusFilter === "pending") {
        matchesStatus = currentStatus === "pending";
      }

      // Category filter
      const matchesCategory =
        categoryFilter === "all" ||
        (skill.category_display_name ?? skill.category_name ?? "") ===
          categoryFilter;

      // Owner filter
      const matchesOwner =
        ownerFilter === "all" || isSuperAdmin || owns("skill", skill.skill_id);

      return matchesSearch && matchesStatus && matchesCategory && matchesOwner;
    });
  }, [
    skills,
    search,
    statusFilter,
    categoryFilter,
    ownerFilter,
    isSuperAdmin,
    owns,
  ]);

  const handleRefresh = async () => {
    setRefreshing(true);
    await refreshSkills();
    setRefreshing(false);
  };

  // Ready count for banner
  const readyCount = statusCounts.ready;
  const statusDropdownLabel = (
    statusFilter === "all"
      ? text.statusFilterAll(skills.length)
      : statusFilter === "ready"
        ? text.statusFilterReady(statusCounts.ready)
        : statusFilter === "draft"
          ? text.statusFilterDraft(statusCounts.draft)
          : text.statusFilterPending(statusCounts.pending)
  ).toUpperCase();

  if (loading) {
    return <LoadingSpinner label="Loading Coworker Skills..." />;
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Coworker Skills</h1>
          <p className="text-muted-foreground text-sm">
            Build, generate, and manage agent capabilities
          </p>
        </div>
        <div className="flex items-center gap-2">
          {/* Generate Expert Agents — hidden for now */}
          <Button
            variant="outline"
            className="hidden"
            onClick={() => router.push("/coworker-skills/generate")}
          >
            <Sparkles className="mr-2 h-4 w-4" />
            Generate Coworker Skills
          </Button>
          <Button
            className="bg-[var(--ods-blue-500)] text-white hover:bg-[var(--ods-blue-700)]"
            disabled={!canUsePolicy("skill:create")}
            onClick={() => router.push("/coworker-skills/create")}
          >
            <Plus className="mr-2 h-4 w-4" />
            Create Coworker Skill
          </Button>
        </div>
      </div>

      {/* Search + Filters */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1">
          <Search className="text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2" />
          <Input
            placeholder="Search by name, description, or coworker..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select
          value={statusFilter}
          onValueChange={(v) => setStatusFilter(v as StatusFilter)}
        >
          <SelectTrigger className="w-[150px] shrink-0">
            <SelectValue>{statusDropdownLabel}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">
              {text.statusFilterAll(skills.length)}
            </SelectItem>
            <SelectItem value="ready">
              {text.statusFilterReady(statusCounts.ready)}
            </SelectItem>
            <SelectItem value="draft">
              {text.statusFilterDraft(statusCounts.draft)}
            </SelectItem>
            <SelectItem value="pending">
              {text.statusFilterPending(statusCounts.pending)}
            </SelectItem>
          </SelectContent>
        </Select>
        {categories.length > 0 && (
          <Select
            value={categoryFilter}
            onValueChange={(v) => setCategoryFilter(v)}
          >
            <SelectTrigger className="w-[160px] shrink-0">
              <SelectValue>
                {categoryFilter === "all" ? "All Coworkers" : categoryFilter}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Coworkers</SelectItem>
              {categories.map((cat) => (
                <SelectItem
                  key={cat}
                  value={cat}
                >
                  {cat}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <Select
          value={ownerFilter}
          onValueChange={(v) => setOwnerFilter(v as OwnerFilter)}
        >
          <SelectTrigger className="w-[130px] shrink-0">
            <SelectValue>
              {ownerFilter === "all"
                ? "All Coworker Skills"
                : "My Coworker Skills"}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Coworker Skills</SelectItem>
            <SelectItem value="mine">My Coworker Skills</SelectItem>
          </SelectContent>
        </Select>
        <Button
          variant="outline"
          size="sm"
          className="shrink-0 gap-1.5"
          disabled={refreshing}
          onClick={handleRefresh}
        >
          <RefreshCw
            className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`}
          />
          Refresh
        </Button>
      </div>

      {/* Status Banner */}
      {readyCount > 0 && (
        <div className="flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 px-4 py-2.5">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-green-500" />
          <span className="text-sm text-green-700">
            <span className="font-semibold">
              {text.readyBannerCount(readyCount)}
            </span>{" "}
            {text.readyBannerDetail()}
          </span>
        </div>
      )}

      {/* Grid / Empty state */}
      {filteredSkills.length === 0 ? (
        <div className="text-muted-foreground flex flex-col items-center justify-center gap-3 py-16">
          <p>No coworker skills found.</p>
          <Button
            variant="outline"
            onClick={() => router.push("/coworker-skills/create")}
          >
            Create your first coworker skill
          </Button>
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {filteredSkills.map((skill) => (
            <SkillCard
              key={skill.skill_id}
              skill={skill as SkillCardSkill}
            />
          ))}
        </div>
      )}
    </div>
  );
}
