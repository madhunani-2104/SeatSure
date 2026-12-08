import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  MapPin,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type { GroupInvitePreview } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

export function GroupJoinPage() {
  const { inviteToken } = useParams<{ inviteToken: string }>();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [preview, setPreview] = useState<GroupInvitePreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [joining, setJoining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPreview = useCallback(async () => {
    if (!inviteToken) {
      setError("Invalid invitation link.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await api.previewGroupInvite(inviteToken);
      setPreview(res);
    } catch (err) {
      setPreview(null);
      setError(
        err instanceof ApiError
          ? err.message
          : "This group invitation link is invalid or has expired."
      );
    } finally {
      setLoading(false);
    }
  }, [inviteToken]);

  useEffect(() => {
    loadPreview();
  }, [loadPreview]);

  const handleJoin = async () => {
    if (!inviteToken) return;
    setJoining(true);
    setError(null);
    try {
      const joined = await api.joinGroupByToken(inviteToken);
      pushToast("success", `Joined group "${joined.name}"!`);
      navigate(`/groups/${joined.id}`, { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not join this group booking."
      );
      setJoining(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-xl mx-auto px-4 py-16">
        <div className="h-64 rounded-3xl glass-card animate-pulse" />
      </div>
    );
  }

  return (
    <div className="max-w-xl mx-auto px-4 py-12 space-y-5">
      {error && <AlertBanner type="error" message={error} />}

      {!preview ? (
        <div className="glass-card rounded-3xl p-8 text-center space-y-4">
          <AlertTriangle className="w-10 h-10 text-rose-400 mx-auto" />
          <h1 className="text-xl font-bold text-white">
            Invitation Unavailable
          </h1>
          <p className="text-sm text-slate-400">
            The link may have expired, been rotated by the group creator, or belong to a cancelled group.
          </p>
          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <Link
              to="/groups"
              className="px-4 py-2 rounded-xl text-xs font-semibold bg-navy-900 text-slate-200 border border-indigo-500/25"
            >
              My Groups
            </Link>
            <Link
              to="/events"
              className="px-4 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-violet-600 to-indigo-600 text-white"
            >
              Browse Events
            </Link>
          </div>
        </div>
      ) : (
        <div className="glass-card rounded-3xl p-6 sm:p-8 space-y-5 border border-indigo-500/30">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-indigo-300">
              <Users className="w-4 h-4" />
              <span>Group Booking Invitation</span>
            </span>
            <StatusBadge status={preview.status} />
          </div>

          <div>
            <h1 className="text-2xl font-extrabold text-white">
              {preview.name}
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Organised by{" "}
              <span className="text-slate-200 font-semibold">
                {preview.creator_name}
              </span>
            </p>
          </div>

          <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-4 space-y-2 text-xs text-slate-300">
            <div className="text-sm font-bold text-white">
              {preview.event_title}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-slate-400">
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5 text-violet-400" />
                {preview.event_venue}
              </span>
              <span className="inline-flex items-center gap-1">
                <Calendar className="w-3.5 h-3.5 text-indigo-400" />
                {formatEventDate(preview.event_starts_at)}
              </span>
            </div>
            <div className="pt-2 border-t border-indigo-500/15 grid grid-cols-3 gap-2">
              <div>
                <div className="text-slate-400 text-[10px] uppercase">
                  Price
                </div>
                <div className="font-bold text-white">
                  {formatPrice(preview.event_price_cents)}
                </div>
              </div>
              <div>
                <div className="text-slate-400 text-[10px] uppercase">
                  Group Slots
                </div>
                <div className="font-bold text-indigo-200 tabular-nums">
                  {preview.active_member_count}/{preview.target_size}
                </div>
              </div>
              <div>
                <div className="text-slate-400 text-[10px] uppercase">
                  Event Open
                </div>
                <div className="font-bold text-emerald-300 tabular-nums">
                  {preview.event_available_seats} seats
                </div>
              </div>
            </div>
          </div>

          {!preview.eligible && preview.ineligible_reason && (
            <AlertBanner type="error" message={preview.ineligible_reason} />
          )}

          {preview.already_member ? (
            <Link
              to={`/groups/${preview.group_id}`}
              className="w-full py-3 px-4 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 flex items-center justify-center gap-2"
            >
              <span>Open Group Workspace</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <button
              type="button"
              disabled={!preview.eligible || joining}
              onClick={handleJoin}
              className="w-full py-3 px-4 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 disabled:opacity-50 flex items-center justify-center gap-2"
            >
              <span>
                {joining ? "Joining Group..." : "Join Group Booking"}
              </span>
              <ArrowRight className="w-4 h-4" />
            </button>
          )}
        </div>
      )}
    </div>
  );
}
