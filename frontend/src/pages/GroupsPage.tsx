import { Calendar, PlusCircle, RefreshCw, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { GroupDetailCard } from "../components/GroupBookingPanel";
import { useToast } from "../context/ToastContext";
import type { EventSeatOut, GroupBooking } from "../types/api";

export function GroupsPage() {
  const { groupId } = useParams<{ groupId?: string }>();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [groups, setGroups] = useState<GroupBooking[]>([]);
  const [selectedSeats, setSelectedSeats] = useState<EventSeatOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadGroups = useCallback(async () => {
    try {
      const list = await api.listMyGroups();
      setGroups(list);
      const targetId = groupId || list[0]?.id;
      if (targetId && !groupId && list.length > 0) {
        navigate(`/groups/${list[0].id}`, { replace: true });
      }
      const activeGroup = list.find((g) => g.id === targetId) ?? null;
      if (activeGroup && activeGroup.event_seating_mode === "assigned") {
        try {
          const mapData = await api.getEventSeatMap(activeGroup.event_id, 1);
          setSelectedSeats(
            mapData.seats.filter((s) => s.status === "available")
          );
        } catch {
          setSelectedSeats([]);
        }
      } else {
        setSelectedSeats([]);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load your group bookings."
      );
    } finally {
      setLoading(false);
    }
  }, [groupId, navigate]);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  const activeGroup =
    groups.find((g) => g.id === groupId) ?? groups[0] ?? null;

  const replaceGroup = (updated: GroupBooking) => {
    setGroups((prev) =>
      prev.map((g) => (g.id === updated.id ? updated : g))
    );
  };

  const handleClaim = async (gid: string, seatId?: string) => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await api.claimGroupSeat(gid, seatId);
      replaceGroup(updated);
      const msg = "Seat reserved under group hold! Click Confirm Booking before expiry.";
      setSuccess(msg);
      pushToast("success", msg);
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not claim seat."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleReleaseClaim = async (gid: string) => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      if (activeGroup?.my_member?.hold_id) {
        clearHoldIdempotencyKey(activeGroup.my_member.hold_id);
      }
      const updated = await api.releaseGroupClaim(gid);
      replaceGroup(updated);
      const msg = "Seat claim released back to live event availability.";
      setSuccess(msg);
      pushToast("info", msg);
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not release claim."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmSeat = async (group: GroupBooking) => {
    const holdId = group.my_member?.hold_id;
    if (!holdId) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const idemKey = getOrCreateHoldIdempotencyKey(holdId);
      await api.confirmGroupSeat(group.id, idemKey);
      const msg = `Confirmed your seat for ${group.event_title ?? group.name}!`;
      setSuccess(msg);
      pushToast("success", msg);
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not confirm your group seat."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleInvite = async (gid: string, email: string) => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await api.inviteGroupMember(gid, email);
      replaceGroup(updated);
      setSuccess(`Invited ${email} to the group.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invite failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleRotateToken = async (gid: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.rotateGroupToken(gid);
      replaceGroup(updated);
      pushToast("info", "Generated a fresh invitation link.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to rotate link.");
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveMember = async (gid: string, memberId: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.removeGroupMember(gid, memberId);
      replaceGroup(updated);
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to remove member."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleLeave = async (gid: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.leaveGroup(gid);
      pushToast("info", "Left group booking.");
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to leave group."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCancelGroup = async (gid: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.cancelGroupBooking(gid);
      replaceGroup(updated);
      pushToast("info", "Group booking cancelled and unconfirmed claims released.");
      await loadGroups();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to cancel group."
      );
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-10">
        <div className="h-64 rounded-3xl glass-card animate-pulse" />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
            <Users className="w-7 h-7 text-indigo-400" />
            <span>Group Bookings</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Coordinate team seat claims with unguessable invite links, live hold timers, and individual booking confirmations.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start">
          <button
            type="button"
            onClick={loadGroups}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold bg-navy-900 hover:bg-navy-800 text-slate-200 border border-indigo-500/25"
          >
            <RefreshCw className="w-3.5 h-3.5 text-indigo-300" />
            <span>Refresh</span>
          </button>
          <Link
            to="/events"
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-violet-600 to-indigo-600 text-white"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>Start New Group</span>
          </Link>
        </div>
      </div>

      {error && (
        <AlertBanner
          type="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}
      {success && (
        <AlertBanner
          type="success"
          message={success}
          onDismiss={() => setSuccess(null)}
        />
      )}

      {groups.length === 0 ? (
        <div className="glass-card rounded-3xl p-10 text-center space-y-4">
          <Users className="w-10 h-10 text-indigo-400 mx-auto" />
          <div className="text-lg font-bold text-white">
            No Group Bookings Yet
          </div>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Open any published event and use the <strong>Start Group</strong> panel to generate an invitation link for friends or teammates.
          </p>
          <Link
            to="/events"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600"
          >
            <Calendar className="w-4 h-4" />
            <span>Explore Events</span>
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Your Groups ({groups.length})
            </div>
            {groups.map((grp) => {
              const selected = activeGroup?.id === grp.id;
              return (
                <button
                  key={grp.id}
                  type="button"
                  onClick={() => navigate(`/groups/${grp.id}`)}
                  className={`w-full text-left rounded-2xl p-4 border transition-all ${
                    selected
                      ? "bg-indigo-600/20 border-violet-400/50 shadow-lg shadow-indigo-950/30"
                      : "glass-card border-indigo-500/20 hover:border-indigo-400/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="text-sm font-bold text-white truncate">
                      {grp.name}
                    </span>
                    <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-navy-950 text-indigo-200 border border-indigo-500/25">
                      {grp.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 truncate">
                    {grp.event_title ?? "Event"}
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-300 tabular-nums">
                    <span>
                      {grp.active_member_count}/{grp.target_size} joined
                    </span>
                    <span className="text-emerald-300 font-semibold">
                      {grp.confirmed_count} confirmed
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-8">
            {activeGroup && (
              <GroupDetailCard
                group={activeGroup}
                availableSeatsForPicker={selectedSeats}
                busy={busy}
                onClaimSeat={handleClaim}
                onReleaseClaim={handleReleaseClaim}
                onConfirmSeat={handleConfirmSeat}
                onInviteEmail={handleInvite}
                onRotateToken={handleRotateToken}
                onRemoveMember={handleRemoveMember}
                onLeaveGroup={handleLeave}
                onCancelGroup={handleCancelGroup}
                onRefresh={loadGroups}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
