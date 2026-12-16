import {Trees} from 'lucide-react';
import {Link} from 'react-router-dom';

export function Footer() {
  return (
    <footer className="border-t border-[#D9E2D9] bg-white py-8 text-xs text-[#465B4C]">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div className="flex items-start sm:items-center gap-2.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#14532D]/10 text-[#14532D]">
            <Trees className="h-4 w-4" />
          </div>
          <div>
            <span className="font-semibold text-[#112217]">TREE GUARD Platform</span>
            <span className="block sm:inline sm:ml-2">
              Office of the Sub-Collector, Padmanabhapuram, Revenue Administration, Kanniyakumari District
            </span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-5 font-medium">
          <Link to="/about" className="hover:text-[#14532D]">About</Link>
          <Link to="/map" className="hover:text-[#14532D]">GIS Map</Link>
          <Link to="/track" className="hover:text-[#14532D]">Track Status</Link>
          <Link to="/reports" className="hover:text-[#14532D]">Public Reports</Link>
          <Link to="/login" className="hover:text-[#14532D]">Portal Sign In</Link>
        </div>
      </div>
    </footer>
  );
}
