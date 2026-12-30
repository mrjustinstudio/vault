// Icons come from Lucide (lucide-react, ISC license), the set every one of
// our apps shares: 20 px, Lucide's own stroke, in the text color. Each is
// imported by name, so only the icons used here end up in the page. They are
// hidden from screen readers: each sits beside its label, or the label is
// read instead.
import {
  Archive,
  ArrowLeft,
  ArrowRight,
  Bookmark,
  ChartGantt,
  ChevronLeft,
  ChevronRight,
  Dices,
  CircleAlert,
  Check,
  CircleCheck,
  CircleUser,
  Gamepad2,
  House,
  Images,
  Info,
  Keyboard,
  KeyRound,
  Languages,
  LayoutGrid,
  List,
  ListOrdered,
  Lock,
  LogOut,
  Menu,
  Monitor,
  Moon,
  RotateCw,
  ScrollText,
  Search,
  SearchCheck,
  Server,
  Settings,
  Sparkles,
  Sun,
  Users,
  WifiOff,
  X,
} from 'lucide-react';

const SHARED = { size: 20, className: 'shrink-0', 'aria-hidden': 'true', focusable: 'false' };

export function HomeIcon() {
  return <House {...SHARED} />;
}
export function TimelineIcon() {
  return <ChartGantt {...SHARED} />;
}
export function ConsolesIcon() {
  return <Gamepad2 {...SHARED} />;
}
export function SearchIcon() {
  return <Search {...SHARED} />;
}
export function MyGamesIcon() {
  return <Bookmark {...SHARED} />;
}
export function UsersIcon() {
  return <Users {...SHARED} />;
}
// A cog: the old hand-drawn one looked like the sun beside the theme switch.
export function SettingsIcon() {
  return <Settings {...SHARED} />;
}
export function LogsIcon() {
  return <ScrollText {...SHARED} />;
}
export function AccountIcon() {
  return <CircleUser {...SHARED} />;
}
export function InfoIcon() {
  return <Info {...SHARED} />;
}
export function AlertIcon() {
  return <CircleAlert {...SHARED} />;
}
export function DoneIcon() {
  return <CircleCheck {...SHARED} />;
}
export function LockIcon() {
  return <Lock {...SHARED} />;
}
export function OfflineIcon() {
  return <WifiOff {...SHARED} />;
}
export function KeyIcon() {
  return <KeyRound {...SHARED} />;
}
export function BackupsIcon() {
  return <Archive {...SHARED} />;
}
export function PicturesIcon() {
  return <Images {...SHARED} />;
}
export function ListViewIcon() {
  return <List {...SHARED} />;
}
export function GridViewIcon() {
  return <LayoutGrid {...SHARED} />;
}
export function DeviceThemeIcon() {
  return <Monitor {...SHARED} />;
}
export function SystemIcon() {
  return <Server {...SHARED} />;
}
export function SignOutIcon() {
  return <LogOut {...SHARED} />;
}
export function SunIcon() {
  return <Sun {...SHARED} />;
}
export function MoonIcon() {
  return <Moon {...SHARED} />;
}
export function MenuIcon() {
  return <Menu {...SHARED} />;
}
export function CloseIcon() {
  return <X {...SHARED} />;
}
export function BackIcon() {
  return <ArrowLeft {...SHARED} />;
}
export function ForwardIcon() {
  return <ArrowRight {...SHARED} />;
}
export function ChevronIcon({ direction = 'left' }) {
  return direction === 'right' ? <ChevronRight {...SHARED} /> : <ChevronLeft {...SHARED} />;
}
export function KeyboardIcon() {
  return <Keyboard {...SHARED} />;
}
export function LanguageIcon() {
  return <Languages {...SHARED} />;
}
export function RestartIcon() {
  return <RotateCw {...SHARED} />;
}
export function CheckIcon() {
  return <Check {...SHARED} />;
}
export function PlayIcon() {
  return <Dices {...SHARED} />;
}
export function OwnIcon() {
  return <SearchCheck {...SHARED} />;
}
export function ForYouIcon() {
  return <Sparkles {...SHARED} />;
}
export function ListsIcon() {
  return <ListOrdered {...SHARED} />;
}
