import React, { useState, useEffect } from 'react';
import { Share2, Copy, Trash2, X, UserPlus } from 'lucide-react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import shoppingListService from '../services/shoppingListService';

const ShareListModal = ({ isOpen, onClose, listId, isGuest }) => {
  const [role, setRole] = useState('editor');
  const [inviteUrl, setInviteUrl] = useState('');
  const [collaborators, setCollaborators] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!isOpen || !listId || isGuest) return;
    shoppingListService
      .getCollaborators(listId)
      .then((data) => setCollaborators(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, [isOpen, listId, isGuest]);

  if (!isOpen) return null;

  const handleCreateInvite = async () => {
    setLoading(true);
    try {
      const res = await shoppingListService.shareList(listId, role);
      setInviteUrl(res.invite_url);
      toast.success('Share link generated!');
      const collabs = await shoppingListService.getCollaborators(listId);
      setCollaborators(Array.isArray(collabs) ? collabs : []);
    } catch {
      toast.error('Unable to generate share link.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-md w-full border border-gray-200 dark:border-gray-700 overflow-hidden">
        <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Share2 className="w-5 h-5 text-primary-600" />
            <h2 className="font-bold text-lg text-gray-900 dark:text-white">Share & Collaborate</h2>
          </div>
          <button type="button" onClick={onClose} className="p-1 text-gray-500 hover:bg-gray-100 rounded-lg">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4 space-y-4">
          {isGuest ? (
            <div className="text-center py-4 space-y-3">
              <UserPlus className="w-10 h-10 text-primary-600 mx-auto" />
              <h3 className="font-bold text-gray-900 dark:text-white">Create a Free Account to Share</h3>
              <p className="text-sm text-gray-600 dark:text-gray-400">
                Sign up to invite household members and check off groceries together in real time. Your current guest list will be saved automatically.
              </p>
              <div className="flex justify-center gap-3 pt-2">
                <Link
                  to="/register"
                  onClick={onClose}
                  className="px-5 py-2 rounded-lg bg-primary-600 text-white text-sm font-semibold hover:bg-primary-700"
                >
                  Create Account
                </Link>
                <Link
                  to="/login"
                  onClick={onClose}
                  className="px-5 py-2 rounded-lg border border-gray-300 text-sm font-semibold text-gray-700 dark:text-gray-200"
                >
                  Login
                </Link>
              </div>
            </div>
          ) : (
            <>
              <div className="flex gap-2">
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
                >
                  <option value="editor">Can Edit & Check Off</option>
                  <option value="viewer">View Only</option>
                </select>
                <button
                  type="button"
                  onClick={handleCreateInvite}
                  disabled={loading}
                  className="flex-1 px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-semibold hover:bg-primary-700"
                >
                  {loading ? 'Creating...' : 'Generate Invite Link'}
                </button>
              </div>

              {inviteUrl && (
                <div className="flex items-center gap-2 p-2 rounded-lg bg-gray-50 dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <input
                    type="text"
                    readOnly
                    value={inviteUrl}
                    className="flex-1 text-xs bg-transparent text-gray-700 dark:text-gray-200 outline-none"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      if (navigator.clipboard) {
                        await navigator.clipboard.writeText(inviteUrl);
                        toast.success('Invite link copied!');
                      }
                    }}
                    className="p-1.5 text-primary-600 hover:bg-primary-50 rounded"
                  >
                    <Copy className="w-4 h-4" />
                  </button>
                </div>
              )}

              <div>
                <h4 className="text-xs font-bold uppercase text-gray-400 mb-2">Collaborators</h4>
                <div className="space-y-2 max-h-40 overflow-y-auto">
                  {collaborators.map((c) => (
                    <div
                      key={c.id}
                      className="flex items-center justify-between text-sm p-2 rounded-lg border border-gray-100 dark:border-gray-800"
                    >
                      <div>
                        <span className="font-medium text-gray-800 dark:text-gray-200">
                          {c.user_email || 'Pending Invite'}
                        </span>
                        <span className="ml-2 text-xs text-gray-500">({c.role})</span>
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          await shoppingListService.removeCollaborator(listId, c.id);
                          setCollaborators((prev) => prev.filter((x) => x.id !== c.id));
                        }}
                        className="text-red-500 hover:text-red-700 p-1"
                        title="Remove collaborator"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                  {collaborators.length === 0 && (
                    <p className="text-xs text-gray-500">No collaborators yet.</p>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};

export default ShareListModal;
