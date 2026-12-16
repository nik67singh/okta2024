"use client";

import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Search,
  Trash2,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

import {
  dedupeOwners,
  isOktaEmail,
  isPrimaryOwner,
  ownerFromEmail,
  toOwnershipPayload,
  type OwnershipPayloadOwner,
  type OwnershipUser,
} from "@/components/common/ownership/owners";

export {
  isOktaEmail,
  ownerFromEmail,
  toOwnershipPayload,
  type OwnershipPayloadOwner,
  type OwnershipUser,
};

interface OwnershipSectionProps {
  owners: OwnershipUser[];
  onOwnersChange: (owners: OwnershipUser[]) => void;
  className?: string;
  title?: string;
  description?: string;
  addHelpText?: string;
  showHeader?: boolean;
  disabled?: boolean;
}

interface SuccessBanner {
  message: string;
}

export function OwnershipSection({
  owners,
  onOwnersChange,
  className,
  title = "Define ownership",
  description = "Add anyone at Okta you would like to give access to this agent.",
  addHelpText = "Add Okta users you would like to grant access to this agent. Use commas to separate multiple email addresses.",
  showHeader = true,
  disabled = false,
}: OwnershipSectionProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [page, setPage] = useState(1);
  const [ownerEmailInput, setOwnerEmailInput] = useState("");
  const [submittedAdd, setSubmittedAdd] = useState(false);
  const [successBanner, setSuccessBanner] = useState<SuccessBanner | null>(
    null,
  );
  const [rowsPerPage, setRowsPerPage] = useState(9);

  const displayOwners = useMemo(() => dedupeOwners(owners), [owners]);

  const parsedOwnerEmails = ownerEmailInput
    .split(/[;,\n]/)
    .map((email) => email.trim().toLowerCase())
    .filter(Boolean);
  const invalidOwnerEmails = parsedOwnerEmails.filter(
    (email) => !isOktaEmail(email),
  );
  const duplicateOwnerEmails = parsedOwnerEmails.filter((email, index) => {
    const alreadyTyped = parsedOwnerEmails.indexOf(email) !== index;
    const alreadyAdded = displayOwners.some(
      (owner) => owner.email.toLowerCase() === email,
    );
    return alreadyTyped || alreadyAdded;
  });
  const emptyEmailError = submittedAdd && parsedOwnerEmails.length === 0;
  const emailError = submittedAdd && invalidOwnerEmails.length > 0;
  const duplicateEmailError = submittedAdd && duplicateOwnerEmails.length > 0;

  const filteredOwners = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return displayOwners;
    return displayOwners.filter((owner) =>
      `${owner.name} ${owner.email}`.toLowerCase().includes(query),
    );
  }, [displayOwners, searchQuery]);

  const visibleOwners = useMemo(() => {
    const start = (page - 1) * rowsPerPage;
    return filteredOwners.slice(start, start + rowsPerPage);
  }, [filteredOwners, page, rowsPerPage]);

  const totalPages = Math.max(
    1,
    Math.ceil(filteredOwners.length / rowsPerPage),
  );
  const selectedCount = disabled ? 0 : selectedIds.size;
  const firstRow =
    filteredOwners.length === 0 ? 0 : (page - 1) * rowsPerPage + 1;
  const lastRow = Math.min(page * rowsPerPage, filteredOwners.length);
  const selectableVisibleOwners = visibleOwners.filter(
    (owner) => !disabled && !isPrimaryOwner(owner),
  );
  const allVisibleSelected =
    selectableVisibleOwners.length > 0 &&
    selectableVisibleOwners.every((owner) => selectedIds.has(owner.id));

  const updateOwners = (nextOwners: OwnershipUser[]) => {
    const dedupedOwners = dedupeOwners(nextOwners);
    onOwnersChange(dedupedOwners);
    setSelectedIds((prev) => {
      const validIds = new Set(dedupedOwners.map((owner) => owner.id));
      return new Set([...prev].filter((id) => validIds.has(id)));
    });
    setPage((current) =>
      Math.min(
        current,
        Math.max(1, Math.ceil(dedupedOwners.length / rowsPerPage)),
      ),
    );
  };

  const toggleOwner = (owner: OwnershipUser) => {
    if (disabled || isPrimaryOwner(owner)) return;
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(owner.id)) next.delete(owner.id);
      else next.add(owner.id);
      return next;
    });
  };

  const toggleVisible = () => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (allVisibleSelected) {
        selectableVisibleOwners.forEach((owner) => next.delete(owner.id));
      } else {
        selectableVisibleOwners.forEach((owner) => next.add(owner.id));
      }
      return next;
    });
  };

  const addOwner = () => {
    if (disabled) return;
    setSubmittedAdd(true);
    if (
      parsedOwnerEmails.length === 0 ||
      invalidOwnerEmails.length > 0 ||
      duplicateOwnerEmails.length > 0
    ) {
      return;
    }

    const newOwners = parsedOwnerEmails.map((email) => ownerFromEmail(email));
    const creatorOwners = displayOwners.filter(isPrimaryOwner);
    const nonCreatorOwners = displayOwners.filter(
      (owner) => !isPrimaryOwner(owner),
    );
    updateOwners([...creatorOwners, ...newOwners, ...nonCreatorOwners]);
    setPage(1);
    const firstNewOwner = newOwners[0];
    if (firstNewOwner) {
      setSuccessBanner({ message: `${firstNewOwner.email} has been added.` });
    }
    setOwnerEmailInput("");
    setSubmittedAdd(false);
  };

  const removeOwners = (ids: Set<string>) => {
    if (disabled || ids.size === 0) return;
    const removedOwners = displayOwners.filter(
      (owner) => !isPrimaryOwner(owner) && ids.has(owner.id),
    );
    updateOwners(
      displayOwners.filter(
        (owner) => isPrimaryOwner(owner) || !ids.has(owner.id),
      ),
    );
    if (removedOwners.length === 1) {
      setSuccessBanner({
        message: `${removedOwners[0]!.email} has been removed.`,
      });
      return;
    }
    if (removedOwners.length > 1) {
      setSuccessBanner({
        message: `${removedOwners.length} owners have been removed.`,
      });
    }
  };

  const removeOne = (ownerId: string) => removeOwners(new Set([ownerId]));

  return (
    <section
      className={cn("bg-background rounded-lg border p-6 shadow-sm", className)}
    >
      <div className="space-y-8">
        {showHeader && (
          <div className="space-y-3">
            <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
            <p className="text-muted-foreground text-base">{description}</p>
          </div>
        )}

        {successBanner && (
          <div
            role="status"
            className="flex items-center gap-4 rounded-lg border border-green-300 bg-green-50 px-5 py-4 text-green-950"
          >
            <CheckCircle2 className="h-6 w-6 shrink-0 text-green-700" />
            <p className="min-w-0 flex-1 text-base">{successBanner.message}</p>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Dismiss success message"
              onClick={() => setSuccessBanner(null)}
              className="text-green-950 hover:bg-green-100"
            >
              <X className="h-5 w-5" />
            </Button>
          </div>
        )}

        <div className="space-y-2">
          <Label
            htmlFor="owner-email-input"
            className="text-base font-medium"
          >
            Owner email address
          </Label>
          <p className="text-muted-foreground text-sm">{addHelpText}</p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Input
              id="owner-email-input"
              value={ownerEmailInput}
              onChange={(event) => setOwnerEmailInput(event.target.value)}
              disabled={disabled}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  addOwner();
                }
              }}
              placeholder="Add users by email address"
              aria-invalid={
                emptyEmailError || emailError || duplicateEmailError
              }
              className="h-11 text-base"
            />
            <Button
              type="button"
              onClick={addOwner}
              disabled={disabled}
              className="h-11 px-6"
            >
              Add
            </Button>
          </div>
          {emptyEmailError && (
            <p className="text-destructive text-xs">
              Enter at least one owner email address.
            </p>
          )}
          {emailError && (
            <p className="text-destructive text-xs">
              Enter valid @okta.com email addresses.
            </p>
          )}
          {duplicateEmailError && (
            <p className="text-destructive text-xs">
              This owner is already added.
            </p>
          )}
        </div>

        <div className="space-y-4">
          <div>
            <h3 className="text-lg font-medium">
              Owners ({displayOwners.length})
            </h3>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative min-w-0 flex-1 sm:max-w-xl">
              <Search className="text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2" />
              <Input
                aria-label="Search owners"
                value={searchQuery}
                onChange={(event) => {
                  setSearchQuery(event.target.value);
                  setPage(1);
                }}
                placeholder="Search..."
                className="h-10 rounded-md bg-slate-50 pl-10 text-sm"
              />
            </div>
            <div className="flex gap-2 sm:shrink-0">
              <Button
                type="button"
                variant="secondary"
                onClick={() => removeOwners(selectedIds)}
                disabled={disabled || selectedCount === 0}
                className="h-10 px-4 text-sm"
              >
                Remove
              </Button>
            </div>
          </div>

          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader className="bg-slate-50">
                <TableRow className="hover:bg-transparent">
                  <TableHead className="w-12 pl-4">
                    <Checkbox
                      aria-label="Select visible owners"
                      checked={allVisibleSelected}
                      disabled={
                        disabled || selectableVisibleOwners.length === 0
                      }
                      onCheckedChange={toggleVisible}
                    />
                  </TableHead>
                  <TableHead className="w-[240px] text-xs font-bold tracking-wide uppercase">
                    Owner name
                  </TableHead>
                  <TableHead className="text-xs font-bold tracking-wide uppercase">
                    Email address
                  </TableHead>
                  <TableHead className="w-36" />
                  <TableHead className="w-16" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {visibleOwners.length === 0 && (
                  <TableRow className="hover:bg-transparent">
                    <TableCell
                      colSpan={5}
                      className="h-24 text-center"
                    >
                      <div className="space-y-1">
                        <p className="font-medium">No owners found</p>
                        <p className="text-muted-foreground text-sm">
                          Try a different name or email address.
                        </p>
                      </div>
                    </TableCell>
                  </TableRow>
                )}
                {visibleOwners.map((owner) => (
                  <TableRow
                    key={owner.id}
                    className="h-14"
                  >
                    <TableCell className="pl-4">
                      <Checkbox
                        aria-label={`Select ${owner.name}`}
                        checked={selectedIds.has(owner.id)}
                        disabled={disabled || isPrimaryOwner(owner)}
                        className={cn(
                          isPrimaryOwner(owner) &&
                            "border-muted-foreground/30 bg-muted opacity-50",
                        )}
                        onCheckedChange={() => toggleOwner(owner)}
                      />
                    </TableCell>
                    <TableCell className="text-sm font-normal">
                      {owner.name}
                    </TableCell>
                    <TableCell className="text-sm">{owner.email}</TableCell>
                    <TableCell>
                      {isPrimaryOwner(owner) && (
                        <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-bold tracking-wide text-indigo-600 uppercase">
                          Primary owner
                        </span>
                      )}
                    </TableCell>
                    <TableCell>
                      {isPrimaryOwner(owner) || disabled ? null : (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          aria-label={`Remove ${owner.name}`}
                          onClick={() => removeOne(owner.id)}
                          className="text-muted-foreground hover:text-foreground"
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="text-muted-foreground flex flex-col gap-3 border-t px-4 py-3 text-sm sm:flex-row sm:items-center">
              <div className="flex items-center gap-3">
                <span>Rows per page</span>
                <Select
                  value={String(rowsPerPage)}
                  onValueChange={(value) => {
                    setRowsPerPage(Number(value));
                    setPage(1);
                  }}
                >
                  <SelectTrigger
                    aria-label="Rows per page"
                    className="h-9 w-16"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {[5, 9, 15, 30].map((option) => (
                      <SelectItem
                        key={option}
                        value={String(option)}
                      >
                        {option}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <span>
                {firstRow}-{lastRow} of {filteredOwners.length} rows
              </span>
              <div className="flex items-center gap-3 sm:ml-auto">
                <span>Page</span>
                <Select
                  value={String(page)}
                  onValueChange={(value) => setPage(Number(value))}
                >
                  <SelectTrigger
                    aria-label="Owners page"
                    className="h-9 w-14"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Array.from({ length: totalPages }, (_, idx) => (
                      <SelectItem
                        key={idx + 1}
                        value={String(idx + 1)}
                      >
                        {idx + 1}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Previous owners page"
                  disabled={page === 1}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                >
                  <ChevronLeft className="h-5 w-5" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Next owners page"
                  disabled={page === totalPages}
                  onClick={() =>
                    setPage((current) => Math.min(totalPages, current + 1))
                  }
                >
                  <ChevronRight className="h-5 w-5" />
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
