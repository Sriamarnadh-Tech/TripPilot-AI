import React, { useState } from 'react';
import { LogOut, UserCheck, X } from 'lucide-react';
import { UserProfile } from '../types/travel';

interface UserProfileModalProps {
  open: boolean;
  user: UserProfile;
  onClose: () => void;
  onSignOut: () => void | Promise<void>;
}

export const UserProfileModal: React.FC<UserProfileModalProps> = ({
  open,
  user,
  onClose,
  onSignOut,
}) => {
  const [signingOut, setSigningOut] = useState(false);

  if (!open) return null;

  const handleSignOutClick = async () => {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await onSignOut();
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-modal-title"
    >
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400">
              <UserCheck className="h-5 w-5" />
            </span>
            <div>
              <h2
                id="profile-modal-title"
                className="font-display text-lg font-bold text-slate-900 dark:text-white"
              >
                {user.name}
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {user.role} session · {user.email}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close profile dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-5 flex justify-end">
          <button
            type="button"
            disabled={signingOut}
            onClick={handleSignOutClick}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-4 text-xs font-semibold text-red-600 transition-colors hover:bg-red-50 disabled:opacity-60 dark:border-slate-700 dark:text-red-400 dark:hover:bg-red-950/40"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>{signingOut ? 'Signing out...' : 'Lock / Sign Out'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
