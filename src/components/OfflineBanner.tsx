import {WifiOff} from 'lucide-react';
import {useOnlineStatus} from '../hooks/useOnlineStatus';

export function OfflineBanner() {
  const isOnline = useOnlineStatus();
  if (isOnline) return null;

  return (
    <div className="fixed bottom-4 left-4 z-50 flex items-center gap-2 rounded-lg border border-amber-700 bg-amber-600 px-3.5 py-2 text-xs font-medium text-white shadow-md">
      <WifiOff className="h-4 w-4 shrink-0" />
      <span>Offline Mode — Field inspection entries will queue locally and sync automatically.</span>
    </div>
  );
}
