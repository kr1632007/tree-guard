import {FormEvent, useEffect, useState} from 'react';
import {useAuth} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

export function ProfilePanel() {
  const {user, refreshProfile} = useAuth();
  const [fullName, setFullName] = useState('');
  const [mobile, setMobile] = useState('');
  const [address, setAddress] = useState('');
  const [designation, setDesignation] = useState('');
  const [department, setDepartment] = useState('');
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileMsg, setProfileMsg] = useState('');
  const [profileErr, setProfileErr] = useState('');

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [pwBusy, setPwBusy] = useState(false);
  const [pwMsg, setPwMsg] = useState('');
  const [pwErr, setPwErr] = useState('');

  useEffect(() => {
    if (!user) return;
    setFullName(user.full_name);
    setMobile(user.mobile);
    setAddress(user.address || '');
    setDesignation(user.designation || '');
    setDepartment(user.department || '');
  }, [user]);

  if (!user) return null;

  const isOfficial = user.roles.some((r) => r !== 'CITIZEN');

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setProfileErr('');
    setProfileMsg('');
    setProfileBusy(true);
    try {
      await api.patch('/api/auth/profile', {
        full_name: fullName,
        mobile,
        address: address || null,
        designation: isOfficial ? designation || null : undefined,
        department: isOfficial ? department || null : undefined,
      });
      await refreshProfile();
      setProfileMsg('Account profile details updated.');
    } catch (err) {
      setProfileErr(extractApiError(err, 'Unable to update profile details.'));
    } finally {
      setProfileBusy(false);
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwErr('');
    setPwMsg('');
    if (newPassword !== confirmPassword) {
      setPwErr('New password and confirmation do not match.');
      return;
    }
    setPwBusy(true);
    try {
      const res = await api.post('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setPwMsg(res.data.message || 'Password updated successfully.');
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setPwErr(extractApiError(err, 'Unable to update password.'));
    } finally {
      setPwBusy(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Account Preferences
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">Account Profile &amp; Security</h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          Manage your verified TREE GUARD contact details and account credentials.
        </p>
      </div>

      <form onSubmit={handleSaveProfile} className="tg-surface-card space-y-4 p-6 text-sm">
        <div className="flex flex-wrap items-center justify-between border-b border-[#D9E2D9] pb-3">
          <div>
            <p className="text-xs text-[#465B4C]">Registered Email</p>
            <p className="font-mono font-semibold text-[#112217]">{user.email}</p>
          </div>
          <div className="text-right">
            <p className="text-xs text-[#465B4C]">Assigned Role(s)</p>
            <p className="font-mono font-semibold text-[#14532D]">{user.roles.join(', ')}</p>
          </div>
        </div>

        {profileErr && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{profileErr}</div>
        )}
        {profileMsg && (
          <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-2 text-xs font-medium text-[#14532D]">
            {profileMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">Full Name *</label>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="tg-input"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">Mobile *</label>
            <input
              type="text"
              required
              minLength={8}
              value={mobile}
              onChange={(e) => setMobile(e.target.value)}
              className="tg-input font-mono"
            />
          </div>
          {isOfficial && (
            <>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Designation</label>
                <input
                  type="text"
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  className="tg-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Department</label>
                <input
                  type="text"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  className="tg-input"
                />
              </div>
            </>
          )}
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">Address</label>
            <input type="text" value={address} onChange={(e) => setAddress(e.target.value)} className="tg-input" />
          </div>
        </div>

        <button type="submit" disabled={profileBusy} className="tg-btn-primary">
          {profileBusy ? 'Saving Profile...' : 'Save Profile Changes'}
        </button>
      </form>

      <form onSubmit={handleChangePassword} className="tg-surface-card space-y-4 p-6 text-sm">
        <h2 className="text-base font-semibold text-[#112217]">Change Password</h2>
        {pwErr && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{pwErr}</div>
        )}
        {pwMsg && (
          <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-2 text-xs font-medium text-[#14532D]">
            {pwMsg}
          </div>
        )}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">Current Password *</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="tg-input"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">New Password (min 8) *</label>
            <input
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="tg-input"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#465B4C]">Confirm New Password *</label>
            <input
              type="password"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="tg-input"
            />
          </div>
        </div>
        <button type="submit" disabled={pwBusy} className="tg-btn-secondary text-[#14532D]">
          {pwBusy ? 'Updating Password...' : 'Update Password'}
        </button>
      </form>
    </div>
  );
}
