import { createContext, useContext, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react';
import { Flower2, Moon, Sprout, Sun, Truck, UtensilsCrossed } from 'lucide-react';
import type { DeliveryServiceProfile } from '@workspace/api-client-react';

export const SERVICE_PROFILES: Record<DeliveryServiceProfile, {
  title: string;
  shortTitle: string;
  accent: string;
  primary: string;
  image: string;
  imageAlt: string;
  bottomImage: string;
  bottomImageAlt: string;
  headline: string;
  description: string;
  cargoTypes: { value: string; label: string }[];
  timeWindows: string[];
  packaging: string;
}> = {
  farm: {
    title: 'Корма для животных и фермерские продукты',
    shortTitle: 'Ферма и корма',
    accent: '#059669',
    primary: '#047857',
    image: 'images/profile-farm.webp',
    imageAlt: 'Корма для животных и свежие продукты в многоразовом термобоксе',
    bottomImage: 'images/feed-farm-bottom.webp',
    bottomImageAlt: 'Открытая коробка с фермерскими овощами, сыром и натуральным кормом',
    headline: 'Свежие продукты — прямо к двери.',
    description: 'Корма, фермерские наборы и товары с контролем веса, бережной упаковкой и доставкой без контакта.',
    cargoTypes: [{ value: 'pet_food', label: 'Корм для животных' }, { value: 'farm_box', label: 'Фермерский набор' }],
    timeWindows: ['09:00–12:00', '12:00–16:00', '16:00–20:00'],
    packaging: 'Эко-ящики и термобоксы',
  },
  meals: {
    title: 'Рационы питания, обеды и кейтеринг',
    shortTitle: 'Рационы и обеды',
    accent: '#EA580C',
    primary: '#C2410C',
    image: 'images/profile-meals.webp',
    imageAlt: 'Готовые сбалансированные обеды в контейнерах и термосумке',
    bottomImage: 'images/food-catering-bottom.webp',
    bottomImageAlt: 'Полезные рационы в ланч-боксах и смузи в офисе',
    headline: 'Ваш рацион — точно к завтраку.',
    description: 'Привозим готовые рационы и обеды в выбранный утренний слот. Термосумки возвращаются в оборот.',
    cargoTypes: [{ value: 'meal', label: 'Рацион питания' }, { value: 'catering', label: 'Обед или кейтеринг' }],
    timeWindows: ['06:00–09:00'],
    packaging: 'Возвратные термосумки',
  },
  flowers: {
    title: 'Цветы, подарки и экспресс-курьеры',
    shortTitle: 'Цветы и подарки',
    accent: '#BE123C',
    primary: '#9F1239',
    image: 'images/profile-flowers.webp',
    imageAlt: 'Букет цветов в крафтовой упаковке с открыткой',
    bottomImage: 'images/flowers-express-bottom.webp',
    bottomImageAlt: 'Дизайнерский букет в аквабоксе у двери квартиры',
    headline: 'Тёплые слова — вовремя.',
    description: 'Бережно доставим букет и подарок по Омску за 60 минут. Добавьте пожелание и получите фото вручения.',
    cargoTypes: [{ value: 'flowers', label: 'Букет цветов' }, { value: 'gift', label: 'Подарок' }],
    timeWindows: ['В течение 60 минут', '10:00–14:00', '14:00–18:00'],
    packaging: 'Аквабоксы и вазы',
  },
  cargo: {
    title: 'Мебель, бытовая техника и сборные грузы',
    shortTitle: 'Мебель и грузы',
    accent: '#D97706',
    primary: '#92400E',
    image: 'images/profile-cargo.webp',
    imageAlt: 'Подготовленная к перевозке мебель и коробки у грузового автомобиля',
    bottomImage: 'images/furniture-cargo-bottom.webp',
    bottomImageAlt: 'Грузчики бережно заносят защищённую плёнкой мебель в дом',
    headline: 'Крупный груз — по понятному маршруту.',
    description: 'Рассчитываем массу, объём и загрузку Газели. Учтём этаж, ручной подъём и подготовим транспортную накладную.',
    cargoTypes: [{ value: 'furniture', label: 'Мебель' }, { value: 'appliance', label: 'Бытовая техника' }, { value: 'pallet', label: 'Сборный груз / паллета' }],
    timeWindows: ['09:00–13:00', '13:00–17:00', '17:00–21:00'],
    packaging: 'Возвратная упаковка и паллеты',
  },
};

type ServiceProfileContextValue = {
  profile: DeliveryServiceProfile;
  setProfile: (profile: DeliveryServiceProfile) => void;
};

const ServiceProfileContext = createContext<ServiceProfileContextValue | null>(null);
const PROFILE_STORAGE_KEY = 'omsk-delivery-service-profile';
const PROFILE_IDS = Object.keys(SERVICE_PROFILES) as DeliveryServiceProfile[];
type ColorTheme = 'light' | 'dark';
type ThemeContextValue = { theme: ColorTheme; toggleTheme: () => void };
const ThemeContext = createContext<ThemeContextValue | null>(null);
const THEME_STORAGE_KEY = 'omsk-delivery-color-theme';

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<ColorTheme>(() => {
    if (typeof window === 'undefined') return 'light';
    return window.localStorage.getItem(THEME_STORAGE_KEY) === 'dark' ? 'dark' : 'light';
  });

  useLayoutEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.classList.toggle('dark', theme === 'dark');
    root.style.colorScheme = theme;
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  }, [theme]);

  const value = useMemo(() => ({
    theme,
    toggleTheme: () => setTheme((current) => current === 'dark' ? 'light' : 'dark'),
  }), [theme]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error('useTheme must be used inside ThemeProvider.');
  return context;
}

export function ServiceProfileProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<DeliveryServiceProfile>(() => {
    if (typeof window === 'undefined') return 'farm';
    const stored = window.localStorage.getItem(PROFILE_STORAGE_KEY);
    return PROFILE_IDS.includes(stored as DeliveryServiceProfile) ? stored as DeliveryServiceProfile : 'farm';
  });

  useEffect(() => {
    const config = SERVICE_PROFILES[profile];
    window.localStorage.setItem(PROFILE_STORAGE_KEY, profile);
    document.documentElement.dataset.serviceProfile = profile;
    document.documentElement.style.setProperty('--profile-accent', config.accent);
    document.documentElement.style.setProperty('--profile-primary', config.primary);
  }, [profile]);

  const value = useMemo(() => ({ profile, setProfile }), [profile]);
  return <ServiceProfileContext.Provider value={value}>{children}</ServiceProfileContext.Provider>;
}

export function useServiceProfile() {
  const context = useContext(ServiceProfileContext);
  if (!context) throw new Error('useServiceProfile must be used inside ServiceProfileProvider.');
  return context;
}

export function ProfileSwitcher({ compact = false }: { compact?: boolean }) {
  const { profile, setProfile } = useServiceProfile();
  const Icon = profile === 'farm' ? Sprout : profile === 'meals' ? UtensilsCrossed : profile === 'flowers' ? Flower2 : Truck;
  return (
    <label className={`profile-switcher ${compact ? 'profile-switcher-compact' : ''}`} style={{color:SERVICE_PROFILES[profile].primary}}>
      <span>Направление</span>
      <Icon className="profile-switcher-icon" size={15} aria-hidden="true"/>
      <select
        aria-label="Профиль службы доставки"
        value={profile}
        onChange={(event) => setProfile(event.target.value as DeliveryServiceProfile)}
      >
        {PROFILE_IDS.map((id) => <option key={id} value={id} title={SERVICE_PROFILES[id].title}>{SERVICE_PROFILES[id].shortTitle}</option>)}
      </select>
    </label>
  );
}

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggleTheme } = useTheme();
  const nextTheme = theme === 'dark' ? 'light' : 'dark';
  const Icon = theme === 'dark' ? Sun : Moon;
  const action = nextTheme === 'dark' ? 'Включить тёмную тему' : 'Включить светлую тему';

  return (
    <button
      type="button"
      className={`theme-toggle ${compact ? 'theme-toggle-compact' : ''}`}
      aria-label={action}
      aria-pressed={theme === 'dark'}
      title={action}
      onClick={toggleTheme}
    >
      <Icon size={16} aria-hidden="true"/>
      <span>{theme === 'dark' ? 'Тёмная' : 'Светлая'}</span>
    </button>
  );
}
