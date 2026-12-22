import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Route, Switch, Link, useLocation, useParams, Router as WouterRouter } from 'wouter';
import {
  Activity, ArrowDownLeft, ArrowLeft, ArrowRight, Banknote, Box, Check, CheckCircle2, ClipboardList,
  Clock3, Cloud, Copy, Database, Download, FileText, Filter, Flower2, HandCoins, History, KeyRound, MapPin, Navigation, Package, Phone, Plus, RefreshCw, Search, ShieldCheck,
  Sprout, Truck, Upload, UtensilsCrossed, UserRound, Wallet, X
} from 'lucide-react';
import {
  QueryClient, QueryClientProvider, useQueryClient, DeliveryCargoType, DeliveryOrderStatus,
  useGetDeliveryHealth, useGetDeliverySession, useLoginDelivery, useLogoutDelivery, useGetDeliveryPublicSummary,
  useGetDeliveryTariffs, useCalculateDelivery, useCreateDeliveryPublicOrder, useGetDeliveryPublicTracking,
  useGetDeliveryPublicProof, useGetDeliveryDashboard, useGetDeliveryDispatch, useGetDeliveryOrders, useGetDeliveryStaffProof,
  useCreateDeliveryOrder, useGetDeliveryOrder, useUpdateDeliveryOrder, useUpdateDeliveryOrderStatus,
  useRecordDeliveryPayment, useUploadDeliveryProof, useRepeatDeliveryOrder, useGetDeliveryCourierRoute,
  useGetDeliveryReconciliation, useCloseDeliveryShift, useGetDeliveryContainers, useCreateDeliveryContainerMovement,
  useGetDeliveryRetention, useGetDeliveryRouteSheet, useGetDeliveryWaybill,
  getGetDeliverySessionQueryKey, getGetDeliveryDashboardQueryKey, getGetDeliveryDispatchQueryKey,
  getGetDeliveryOrdersQueryKey, getGetDeliveryOrderQueryKey, getGetDeliveryCourierRouteQueryKey,
  getGetDeliveryReconciliationQueryKey, getGetDeliveryContainersQueryKey, getGetDeliveryRetentionQueryKey,
  getGetDeliveryPublicTrackingQueryKey, getGetDeliveryPublicProofQueryKey, getGetDeliveryHealthQueryKey,
  getGetDeliveryStaffProofQueryKey
} from '@workspace/api-client-react';
import type { GetDeliveryOrdersParams, DeliveryOrderStatus as OrderStatus, DeliveryCargoType as CargoType } from '@workspace/api-client-react';
import NotFound from '@/pages/not-found';
import { ErrorBoundary } from '@/components/error-boundary';
import { Toaster } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { ProfileSwitcher, SERVICE_PROFILES, ServiceProfileProvider, ThemeProvider, ThemeToggle, useServiceProfile } from '@/lib/delivery-profiles';

const CityMap = lazy(()=>import('@/components/city-map'));
const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, retry: 1 } } });
const rub = (n?: number) => `${Math.round(n ?? 0).toLocaleString('ru-RU')} ₽`;
const cargoText: Record<string, string> = {
  parcel: 'Посылка', water: 'Вода', perishable: 'Продукты', mixed: 'Сборный груз',
  pet_food: 'Корм для животных', farm_box: 'Фермерский набор', meal: 'Рацион питания',
  catering: 'Обед или кейтеринг', flowers: 'Букет цветов', gift: 'Подарок',
  furniture: 'Мебель', appliance: 'Бытовая техника', pallet: 'Сборный груз / паллета',
};
const statusText: Record<string, string> = { new: 'Новый', assigned: 'Назначен', in_transit: 'В пути', at_location: 'На адресе', delivered: 'Доставлен', no_answer: 'Не ответили', returned: 'Возврат', cancelled: 'Отменён' };
const statusClass = (s: string) => ['delivered'].includes(s) ? 'status-done' : ['in_transit','at_location','assigned'].includes(s) ? 'status-active' : ['no_answer','returned','cancelled'].includes(s) ? 'status-alert' : 'status-new';
const fieldClass = 'field';
const assetUrl = (path: string) => `${import.meta.env.BASE_URL}${path}`;
const flowerCompositionSizes = {
  standard: { label: 'Стандартный букет (S/M)', weightKg: '2', volumeM3: '0.02' },
  large: { label: 'Крупный букет или коробка (L)', weightKg: '4', volumeM3: '0.05' },
  xl: { label: 'Большая корзина / Композиция (XL)', weightKg: '8', volumeM3: '0.12' },
} as const;
type FlowerCompositionSize = keyof typeof flowerCompositionSizes;
const IconButton = ({ children, onClick, title }: { children: ReactNode; onClick?: () => void; title: string }) => <button type="button" aria-label={title} title={title} onClick={onClick} className="btn btn-outline" style={{padding:9}}>{children}</button>;
const PageTitle = ({ kicker, title, detail, action }: { kicker: string; title: string; detail?: string; action?: ReactNode }) => <div className="flex items-end justify-between gap-4 mb-7"><div><div className="text-[10px] font-bold tracking-[.18em] uppercase text-[#72817d] mb-2">{kicker}</div><h1 className="display text-[34px] leading-tight font-extrabold m-0">{title}</h1>{detail && <p className="text-sm text-[#75817d] mt-2 mb-0">{detail}</p>}</div>{action}</div>;
const SkeletonRows = () => <div className="space-y-3 p-5">{[1,2,3,4].map(i=><div key={i} className="flex gap-4 items-center"><div className="skeleton w-9 h-9 rounded-full"/><div className="flex-1 space-y-2"><div className="skeleton w-2/5"/><div className="skeleton w-3/5 h-3"/></div><div className="skeleton w-16"/></div>)}</div>;
const LoadError = ({ retry }: { retry: () => void }) => <div className="card p-8 text-center"><div className="mx-auto mb-3 rounded-full bg-[#f5e5dc] w-11 h-11 grid place-items-center text-[#a5503c]"><RefreshCw size={18}/></div><b>Не удалось загрузить данные</b><p className="text-sm text-[#71807b]">Проверьте соединение и попробуйте ещё раз.</p><button className="btn btn-primary" onClick={retry}>Повторить</button></div>;
const Empty = ({ text }: { text: string }) => <div className="py-12 text-center text-sm text-[#77827c]"><Package className="mx-auto mb-3 text-[#98a69d]" size={28}/>{text}</div>;

function AppShell({ children, title = 'Операционная смена' }: { children: ReactNode; title?: string }) {
  const [path] = useLocation();
  const { profile } = useServiceProfile();
  const profileConfig = SERVICE_PROFILES[profile];
  const session = useGetDeliverySession();
  const logout = useLogoutDelivery();
  const links = [
    { href: '/dashboard', label: 'Сводка', icon: Activity, roles:['owner','dispatcher'] },
    { href: '/dispatch', label: 'Диспетчерская', icon: MapPin, roles:['owner','dispatcher'] },
    { href: '/orders', label: 'Заказы', icon: ClipboardList, roles:['owner','dispatcher','courier'] },
    { href: '/courier', label: 'Мой маршрут', icon: Navigation, roles:['courier'] },
    { href: '/finance', label: 'Касса и смены', icon: Wallet, roles:['owner'] },
    { href: '/containers', label: 'Тара', icon: Box, roles:['owner','dispatcher'] },
    { href: '/retention', label: 'Повторные', icon: RefreshCw, roles:['owner','dispatcher'] },
    { href: '/integrations', label: '1С и Склад', icon: Database, roles:['owner'] }
  ];
  const role = session.data?.user?.role;
  const visibleLinks = links.filter(item=>item.roles.includes(role??'dispatcher'));
  const homePath = role==='courier'?'/courier':'/dashboard';
  const roleNames: Record<string,string> = { owner: 'Владелец', dispatcher: 'Диспетчер', courier: 'Курьер' };
  const nav = (mobile = false) => <>{visibleLinks.map(({href,label,icon:Icon})=><Link key={href} href={href} className={`${mobile ? '' : 'nav-link'} ${path===href?'active':''}`}><Icon size={17}/><span>{label}</span></Link>)}</>;
  return <div className="app-shell">
    <aside className="sidebar"><Link href={homePath} className="flex items-center gap-3 no-underline text-inherit px-2 mb-10"><div className="brand-mark">55</div><div><div className="display font-extrabold text-[15px]">ОмскДоставка</div><div className="text-[10px] text-[#a9b9b1] tracking-[.16em] uppercase mt-1">операционная</div></div></Link>
      <div className="text-[9px] tracking-[.18em] uppercase text-[#89a099] px-3 mb-2 font-bold">Смена сегодня</div><nav className="space-y-1">{nav()}</nav>
      <div className="mt-auto rounded-xl bg-[#29454a] p-3 flex items-center gap-3"><div className="w-9 h-9 rounded-full bg-[#e1a16b] text-[#21373b] font-bold grid place-items-center">{session.data?.user?.name?.slice(0,1) ?? 'Д'}</div><div className="min-w-0 flex-1"><div className="text-xs font-bold truncate">{session.data?.user?.name ?? 'Сотрудник смены'}</div><div className="text-[10px] text-[#a9bbb3]">{roleNames[session.data?.user?.role ?? 'dispatcher']}</div></div><button aria-label="Выйти" title="Выйти" className="text-[#bac9c1] bg-transparent border-0 cursor-pointer" onClick={()=>logout.mutate(undefined,{onSuccess:()=>queryClient.invalidateQueries({queryKey:getGetDeliverySessionQueryKey()})})}><ArrowRight size={16}/></button></div>
    </aside>
    <main className="main-area"><header className="topbar"><div className="flex items-center gap-3 min-w-0"><div className="brand-mark sm:hidden">55</div><span className="font-bold text-sm truncate">{title}</span><span className="status status-active mobile-hide"><span className="w-1.5 h-1.5 rounded-full mr-1.5" style={{background:profileConfig.accent}}/>Смена открыта</span></div><div className="flex items-center gap-3 text-xs text-[#6d7b78]"><ProfileSwitcher compact/><ThemeToggle compact/><span className="mono mobile-hide">{new Intl.DateTimeFormat('ru-RU',{weekday:'short',day:'numeric',month:'long'}).format(new Date())}</span><div className="w-8 h-8 rounded-full bg-[#e5e9df] grid place-items-center text-[#365e57]"><UserRound size={16}/></div></div></header>
      <div className="content">{children}</div>
    </main><nav className="bottom-nav">{nav(true)}</nav>
  </div>;
}

function PublicPage() {
  const { profile } = useServiceProfile();
  const profileConfig = SERVICE_PROFILES[profile];
  const ProfileIcon = profile === 'farm' ? Sprout : profile === 'meals' ? UtensilsCrossed : profile === 'flowers' ? Flower2 : Truck;
  const summary = useGetDeliveryPublicSummary();
  const tariffs = useGetDeliveryTariffs({ serviceProfile: profile });
  const calc = useCalculateDelivery();
  const create = useCreateDeliveryPublicOrder();
  const [, setLocation] = useLocation();
  const [form,setForm] = useState({ customerName:'',customerPhone:'',district:'Центральный округ',address:'',cargoType:DeliveryCargoType.farm_box as CargoType,weightKg:'5',volumeM3:'0.04',express:false,floor:'1',elevator:true,timeWindow:'09:00–12:00',comment:'' });
  const [flowerSize,setFlowerSize] = useState<FlowerCompositionSize>('standard');
  const [profileDetails,setProfileDetails] = useState<Record<string,string|number|boolean>>({
    subscriptionDays: 0, temperatureControlled: true, contactless: true, returnBag: true, giftMessage: '', manualCarry: false,
  });
  const [estimateTotal,setEstimateTotal] = useState<number|null>(null);
  const [estimateLoading,setEstimateLoading] = useState(true);
  const [estimateError,setEstimateError] = useState(false);
  const calcSequence = useRef(0);
  const [receipt,setReceipt] = useState<{number:string;tracking:string;total:number}|null>(null);
  const set = (k:string,v:string|boolean) => setForm(f=>({...f,[k]:v}));
  const setDetail = (k:string,v:string|number|boolean) => setProfileDetails(d=>({...d,[k]:v}));
  useEffect(() => {
    setForm((current) => ({
      ...current,
      cargoType: profileConfig.cargoTypes[0].value as CargoType,
      timeWindow: profileConfig.timeWindows[0],
      express: profile === 'flowers',
      weightKg: profile === 'flowers' ? flowerCompositionSizes.standard.weightKg : '5',
      volumeM3: profile === 'flowers' ? flowerCompositionSizes.standard.volumeM3 : '0.04',
    }));
    setFlowerSize('standard');
    setProfileDetails({subscriptionDays: 0, giftMessage: '', manualCarry: false, temperatureControlled: false, contactless: false, returnBag: false});
  }, [profile, profileConfig]);
  const districts = summary.data?.districts ?? tariffs.data?.map(t=>t.district) ?? ['Центральный округ','Ленинский округ','Октябрьский округ','Советский округ'];
  const submit = (e:FormEvent) => { e.preventDefault(); create.mutate({data:{...form,serviceProfile:profile,profileDetails,weightKg:Number(form.weightKg),volumeM3:Number(form.volumeM3),floor:Number(form.floor),scheduledAt:null}}, {onSuccess:r=>{setReceipt({number:r.orderNumber,tracking:r.trackingNumber,total:r.total});queryClient.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});queryClient.invalidateQueries({queryKey:getGetDeliveryDispatchQueryKey()});queryClient.invalidateQueries({queryKey:getGetDeliveryDashboardQueryKey()});}}); };
  const runCalc = useCallback(() => {
    const sequence = ++calcSequence.current;
    const requestProfile = profile;
    setEstimateLoading(true);
    setEstimateError(false);
    setEstimateTotal(null);
    calc.mutate({data:{district:form.district,cargoType:form.cargoType,serviceProfile:profile,profileDetails,weightKg:Number(form.weightKg),express:form.express,floor:Number(form.floor),elevator:form.elevator}}, {
      onSuccess: result => {
        if (sequence !== calcSequence.current) return;
        setEstimateTotal(result.total);
        setEstimateLoading(false);
      },
      onError: () => {
        if (sequence !== calcSequence.current) return;
        setEstimateError(true);
        setEstimateLoading(false);
      },
    });
  }, [calc.mutate, form, profile, profileDetails]);
  useEffect(() => {
    setEstimateTotal(null);
    setEstimateError(false);
    setEstimateLoading(true);
    const timer = window.setTimeout(runCalc, 200);
    return () => window.clearTimeout(timer);
  }, [runCalc]);
  const chooseFlowerSize = (size: FlowerCompositionSize) => {
    const dimensions = flowerCompositionSizes[size];
    setFlowerSize(size);
    setForm(current => ({...current,weightKg:dimensions.weightKg,volumeM3:dimensions.volumeM3}));
  };
  const timeWindows = profileConfig.timeWindows;
  if (receipt) return <div className="min-h-[100dvh] grid place-items-center p-5"><div className="card max-w-lg w-full p-8 text-center"><div className="w-14 h-14 rounded-full bg-[#e1eee7] text-[#267365] grid place-items-center mx-auto mb-4"><Check size={26}/></div><div className="text-xs uppercase tracking-[.15em] font-bold text-[#71817c]">Заявка принята</div><h1 className="display text-3xl font-extrabold">Заказ {receipt.number}</h1><p className="text-sm text-[#73817d]">Стоимость доставки {rub(receipt.total)}. Статус можно проверить по номеру ниже.</p><div className="mono bg-[#f1f1e9] rounded-lg p-3 mb-5">{receipt.tracking}</div><button className="btn btn-primary" onClick={()=>setLocation(`/track/${receipt.tracking}`)}>Отследить заказ <ArrowRight size={16}/></button></div></div>;
  return <div className="min-h-[100dvh] bg-[#f6f3eb]">
    <header className="flex flex-wrap items-center justify-between gap-4 px-5 md:px-12 py-5 max-w-[1440px] mx-auto"><Link href="/" className="flex items-center gap-3 text-[#23383a] no-underline"><span className="brand-mark">55</span><span><b className="display text-base">ОмскДоставка</b><small className="block text-[9px] uppercase tracking-[.18em] text-[#73817c] mt-1">городская служба доставки</small></span></Link><div className="flex flex-wrap items-center gap-3 md:gap-5"><ProfileSwitcher compact/><ThemeToggle compact/><a className="hidden lg:inline text-sm font-semibold text-[#334c49] no-underline" href="tel:+73812225555">{summary.data?.servicePhone ?? '+7 (3812) 22-55-55'}</a><Link href="/login" className="btn btn-ink">Для сотрудников <ArrowRight size={15}/></Link></div></header>
    <div className="max-w-[1440px] mx-auto px-5 md:px-12 pt-3"><p role="note" className="inline-flex rounded-full bg-[#ece9dd] px-3 py-1.5 text-[10px] text-[#756f5c]">Демо-версия: телефон, тарифы и данные курьеров примерные.</p></div>
    <section className="max-w-[1440px] mx-auto grid md:grid-cols-[1fr_.9fr] gap-8 items-center px-5 md:px-12 pt-8 pb-14">
      <div className="py-7 md:py-14">
        <div className="flex items-center gap-2 text-[11px] uppercase tracking-[.2em] font-bold mb-6" style={{color:profileConfig.primary}}><span className="w-8 h-px" style={{background:profileConfig.accent}}/>Омск · {profileConfig.shortTitle}</div>
        <h1 className="display hero-title text-[72px] leading-[.98] font-extrabold max-w-[700px]">{profileConfig.headline}</h1>
        <p className="text-[#61716e] text-base md:text-lg max-w-[470px] leading-relaxed mt-6">{profileConfig.description}</p>
        <div className="flex flex-wrap gap-3 mt-7"><a href="#calculator" className="btn btn-primary">Рассчитать доставку <ArrowRight size={16}/></a><Link href="/track" className="btn btn-outline"><Navigation size={15}/> Отследить заказ</Link></div>
        <div className="flex gap-8 mt-9 text-xs text-[#61716e]">
          <div><b className="display text-2xl" style={{color:profileConfig.primary}}>{districts.length}</b><span className="block mt-1">округов Омска</span></div>
          <div><b className="display text-2xl" style={{color:profileConfig.primary}}>{profile==='meals'?'06–22':'08–22'}</b><span className="block mt-1">каждый день</span></div>
          <div><b className="display text-2xl" style={{color:profileConfig.primary}}>{profile==='flowers'?'60 мин':'7–14 дней'}</b><span className="block mt-1">{profile==='flowers'?'экспресс-доставка':'удобный график'}</span></div>
        </div>
      </div>
      <div className="relative">
        <div className="absolute -inset-3 border rounded-[28px] rotate-2" style={{borderColor:`${profileConfig.accent}44`}}/>
        <img className="relative rounded-[23px] w-full aspect-[1.04] object-cover shadow-xl" src={assetUrl(profileConfig.image)} alt={profileConfig.imageAlt} fetchPriority="high" decoding="async" width={1200} height={1150}/>
        <div className="absolute bottom-5 left-5 right-5 rounded-xl bg-[#20383c]/90 text-[#f4f1e8] p-4 flex justify-between items-center backdrop-blur-sm"><div><div className="text-[10px] uppercase tracking-[.16em] text-[#b9cbc0]">{profileConfig.packaging}</div><b className="display text-lg">{profileConfig.shortTitle} · доставка по Омску</b></div><div className="w-10 h-10 rounded-full grid place-items-center text-white" style={{background:profileConfig.primary}}><ProfileIcon size={20}/></div></div>
      </div>
    </section>
    <section className="bg-[#e8e8dc] py-14 px-5 md:px-12"><div className="max-w-[1440px] mx-auto grid md:grid-cols-3 gap-7"><div><div className="text-[10px] font-bold uppercase tracking-[.18em] text-[#658078]">01 / Просто</div><h2 className="display text-2xl font-extrabold mt-3">Без звонков диспетчеру</h2><p className="text-sm text-[#667570] leading-relaxed">Укажите адрес, груз и удобное время. Итоговая сумма появится до отправки заявки.</p></div><div><div className="text-[10px] font-bold uppercase tracking-[.18em] text-[#658078]">02 / Надёжно</div><h2 className="display text-2xl font-extrabold mt-3">Видно, где заказ</h2><p className="text-sm text-[#667570] leading-relaxed">Статусы обновляются по ходу маршрута, а после вручения появится фото подтверждения.</p></div><div><div className="text-[10px] font-bold uppercase tracking-[.18em] text-[#658078]">03 / По-омски</div><h2 className="display text-2xl font-extrabold mt-3">Знаем каждый район</h2><p className="text-sm text-[#667570] leading-relaxed">Работаем по всему Омску и ближайшим населённым пунктам без скрытых надбавок.</p></div></div></section>
    <section id="calculator" className="max-w-[1440px] mx-auto px-5 md:px-12 py-16"><div className="grid lg:grid-cols-[.7fr_1.3fr] gap-12"><div><div className="text-[10px] uppercase tracking-[.2em] font-bold" style={{color:profileConfig.primary}}>Расчёт за минуту</div><h2 className="display text-4xl font-extrabold mt-3">Посчитаем маршрут.</h2><p className="text-sm leading-relaxed text-[#6e7b75] max-w-sm mt-4">Выберите район и параметры заказа — тариф пересчитается для профиля «{profileConfig.shortTitle}».</p><div className="mt-8 card overflow-hidden"><img className="w-full h-48 object-cover" src={assetUrl(profileConfig.bottomImage)} alt={profileConfig.bottomImageAlt} loading="lazy" decoding="async" width={960} height={720}/><div className="p-4"><div className="font-bold text-sm">{profileConfig.shortTitle}</div><p className="text-xs text-[#748079] mb-0">{profileConfig.packaging} · доставка по Омску.</p></div></div><div className="card p-4 mt-4"><div className="flex items-center justify-between gap-2"><b className="text-sm">Тарифы по районам</b><span className="text-[10px] font-bold" style={{color:profileConfig.primary}}>{profileConfig.shortTitle}</span></div>{tariffs.data?.length?<div className="mt-3 divide-y divide-[#ebe7dd]">{tariffs.data.map(t=><div key={t.district} className="flex justify-between gap-3 py-2 text-xs"><span>{t.district}</span><b className="mono">{rub(t.basePrice)}</b></div>)}</div>:<p className="text-xs text-[#748079] mt-3 mb-0">Тарифная сетка загружается.</p>}</div></div>
        <form onSubmit={submit} className="card p-5 md:p-7"><div className="rounded-xl p-4 mb-5" style={{background:`${profileConfig.accent}12`,borderLeft:`3px solid ${profileConfig.accent}`}}><div className="font-bold text-sm">{profileConfig.title}</div><div className="text-xs text-[#687773] mt-1">{profileConfig.description}</div></div>{profile==='meals'&&<div className="meal-slot-badge mb-5"><Clock3 size={20}/><span><b>Утренний слот</b><small>06:00–09:00 · доставка к началу дня</small></span></div>}<div className="grid sm:grid-cols-2 gap-4"><label><span className="label">Район доставки</span><select className={fieldClass} value={form.district} onChange={e=>set('district',e.target.value)}>{districts.map(d=><option key={d}>{d}</option>)}</select></label><label><span className="label">Что доставить</span><select className={fieldClass} value={form.cargoType} onChange={e=>set('cargoType',e.target.value)}>{profileConfig.cargoTypes.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}</select></label>{profile==='flowers'?<label className="sm:col-span-2"><span className="label">Размер композиции</span><select className={fieldClass} value={flowerSize} onChange={e=>chooseFlowerSize(e.target.value as FlowerCompositionSize)}>{Object.entries(flowerCompositionSizes).map(([size,option])=><option key={size} value={size}>{option.label}</option>)}</select><span className="block text-xs text-[#7b8580] mt-1">Вес и объём курьер учтёт автоматически.</span></label>:<><label><span className="label">{profile==='cargo'?'Масса груза, кг':'Вес заказа, кг'}</span><input className={fieldClass} type="number" min="0" step=".1" value={form.weightKg} onChange={e=>set('weightKg',e.target.value)}/></label><label><span className="label">Объём, м³</span><input className={fieldClass} type="number" min="0" step=".01" value={form.volumeM3} onChange={e=>set('volumeM3',e.target.value)}/></label></>}<label><span className="label">Этаж доставки</span><input className={fieldClass} type="number" min="1" value={form.floor} onChange={e=>{set('floor',e.target.value);setDetail('manualCarry',Number(e.target.value)>1&&!form.elevator)}}/></label><label><span className="label">Временной слот</span><select className={fieldClass} value={form.timeWindow} onChange={e=>{set('timeWindow',e.target.value);if(profile==='flowers')set('express',e.target.value===profileConfig.timeWindows[0])}}>{timeWindows.map(x=><option key={x}>{x}</option>)}</select></label></div>
        {profile==='farm'&&<div className="grid sm:grid-cols-2 gap-3 mt-4 rounded-xl bg-[#f5f7f2] p-4"><label><span className="label">Регулярная доставка</span><select className={fieldClass} value={String(profileDetails.subscriptionDays)} onChange={e=>setDetail('subscriptionDays',Number(e.target.value))}><option value="0">Разовый заказ</option><option value="7">Каждые 7 дней</option><option value="14">Каждые 14 дней</option></select></label><div className="flex flex-col justify-center gap-3 text-xs"><label className="flex items-center gap-2"><input type="checkbox" checked={Boolean(profileDetails.temperatureControlled)} onChange={e=>setDetail('temperatureControlled',e.target.checked)}/> Термобокс и контроль температуры</label><label className="flex items-center gap-2"><input type="checkbox" checked={Boolean(profileDetails.contactless)} onChange={e=>setDetail('contactless',e.target.checked)}/> Бесконтактно до двери</label></div></div>}
        {profile==='meals'&&<div className="grid sm:grid-cols-2 gap-3 mt-4 rounded-xl bg-[#fff6ef] p-4"><label><span className="label">Подписка на рацион</span><select className={fieldClass} value={String(profileDetails.subscriptionDays)} onChange={e=>setDetail('subscriptionDays',Number(e.target.value))}><option value="0">Разовый заказ</option><option value="5">На 5 дней</option><option value="7">На 7 дней</option><option value="14">На 14 дней</option></select></label><label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={Boolean(profileDetails.returnBag)} onChange={e=>setDetail('returnBag',e.target.checked)}/> Вернуть термосумку при следующем заказе</label><p className="sm:col-span-2 text-xs text-[#8a5b43] m-0">Для рационов доступны приоритетные утренние окна с 06:00 до 09:00.</p></div>}
        {profile==='flowers'&&<div className="mt-4 rounded-xl bg-[#fff2f4] p-4"><label><span className="label">Пожелание для открытки</span><textarea className={fieldClass} maxLength={300} rows={2} value={String(profileDetails.giftMessage)} onChange={e=>setDetail('giftMessage',e.target.value)} placeholder="Текст для получателя"/></label><p className="text-xs text-[#8f4759] mb-0 mt-2">Экспресс-доставка за 60 минут. Фото вручения обязательно.</p></div>}
        {profile==='cargo'&&<div className="mt-4 rounded-xl bg-[#f5f2eb] p-4"><div className="flex justify-between text-xs"><span>Загрузка Газели (оценка)</span><b>{Math.min(100,Math.round(Number(form.weightKg)/800*100))}% · {Number(form.volumeM3).toFixed(2)} м³</b></div><div className="h-2 rounded bg-[#e5ded0] mt-2 overflow-hidden"><div className="h-full rounded" style={{width:`${Math.min(100,Math.round(Number(form.weightKg)/800*100))}%`,background:profileConfig.accent}}/></div><label className="flex items-center gap-2 text-xs mt-3"><input type="checkbox" checked={!form.elevator} onChange={e=>{set('elevator',!e.target.checked);setDetail('manualCarry',e.target.checked&&Number(form.floor)>1)}}/> Нужен ручной подъём на этаж</label><p className="text-xs text-[#756d5b] mt-2 mb-0">ТТН можно распечатать из карточки заказа.</p></div>}
        <div className="flex flex-wrap gap-5 mt-4 text-sm">{profile==='farm'&&<label className="flex gap-2 items-center"><input type="checkbox" checked={form.express} onChange={e=>set('express',e.target.checked)}/> Приоритетная доставка</label>}{profile!=='cargo'&&<label className="flex gap-2 items-center"><input type="checkbox" checked={form.elevator} onChange={e=>{set('elevator',e.target.checked);setDetail('manualCarry',!e.target.checked&&Number(form.floor)>1)}}/> В здании есть лифт</label>}</div>
        <div className="flex items-center justify-between gap-3 border-t border-[#e4e1d7] mt-5 pt-5"><div><div className="text-[10px] uppercase tracking-wider text-[#75817d]">Предварительно</div><div className="display text-2xl font-extrabold" aria-live="polite">{estimateLoading?'Считаем…':estimateTotal!==null?rub(estimateTotal):'— ₽'}</div></div><button type="button" className="btn btn-soft" disabled={calc.isPending} onClick={runCalc}>{calc.isPending?'Считаем…':'Рассчитать'}</button></div>
        {estimateError && <p className="text-sm text-red-700">Не получилось рассчитать. Проверьте параметры и повторите.</p>}
        <div className="border-t border-[#e4e1d7] mt-5 pt-5"><div className="text-sm font-bold mb-4">Оформить заявку</div><div className="grid sm:grid-cols-2 gap-4"><label><span className="label">Ваше имя</span><input required minLength={2} className={fieldClass} value={form.customerName} onChange={e=>set('customerName',e.target.value)} placeholder="Например, Мария"/></label><label><span className="label">Телефон</span><input required className={fieldClass} type="tel" value={form.customerPhone} onChange={e=>set('customerPhone',e.target.value)} placeholder="+7 ___ ___-__-__"/></label><label className="sm:col-span-2"><span className="label">Адрес доставки</span><input required minLength={5} className={fieldClass} value={form.address} onChange={e=>set('address',e.target.value)} placeholder="Улица, дом, квартира"/></label></div><button className="btn btn-primary w-full mt-5" disabled={create.isPending}>{create.isPending?'Отправляем заявку…':'Заказать доставку'} <ArrowRight size={16}/></button>{create.isError&&<p className="text-sm text-red-700">Заявка не отправлена. Проверьте данные и попробуйте ещё раз.</p>}</div>
      </form>
    </div></section>
    <footer className="bg-[#20383c] text-[#d9e1da] px-5 md:px-12 py-8"><div className="max-w-[1440px] mx-auto flex flex-wrap justify-between gap-4 text-xs"><div><b className="display text-base">ОмскДоставка 55</b><p className="text-[#aabbb3]">Своя служба. Свой город.</p></div><div className="flex gap-5 items-center"><a className="text-inherit" href="tel:+73812225555">+7 (3812) 22-55-55</a><Link href="/login" className="text-inherit">Сотрудникам</Link></div></div></footer>
  </div>;
}

function LoginPage() {
  const login = useLoginDelivery();
  const [,setLocation] = useLocation();
  const [role,setRole] = useState<'dispatcher'|'courier'|'owner'>('dispatcher');
  const [password,setPassword] = useState('demo');
  const [driverId,setDriverId] = useState('1');
  const submit = (e:FormEvent) => { e.preventDefault(); login.mutate({data:{role,password,driverId:driverId?Number(driverId):undefined}}, {onSuccess:s=>{queryClient.setQueryData(getGetDeliverySessionQueryKey(),s);setLocation(s.user?.role==='courier'?'/courier':'/dashboard')}}); };
  return <div className="min-h-[100dvh] bg-[#e9e9df] grid md:grid-cols-2"><div className="hidden md:block relative overflow-hidden"><img className="absolute inset-0 w-full h-full object-cover" src={assetUrl('images/delivery-hero.webp')} alt="Городская доставка в Омске"/><div className="absolute inset-0 bg-[#1d3739]/65"/><div className="absolute bottom-12 left-12 right-12 text-[#f4f0e5]"><div className="brand-mark mb-8">55</div><div className="display text-5xl font-extrabold leading-tight">Каждый маршрут<br/>начинается здесь.</div><p className="text-[#ced7ce]">Операционная система ежедневной доставки по Омску.</p></div></div><div className="grid place-items-center p-6"><form onSubmit={submit} className="w-full max-w-md"><Link href="/" className="text-sm text-[#4b6e66] flex items-center gap-2 no-underline mb-9"><ArrowLeft size={16}/> На главную</Link><div className="text-[10px] tracking-[.18em] uppercase font-bold text-[#78837d]">Доступ сотрудника</div><h1 className="display text-4xl font-extrabold mt-2">Войти в смену</h1><p className="text-sm text-[#71807a] mb-7">Выберите роль. В локальном демо код доступа — <b>demo</b>.</p><label className="block mb-4"><span className="label">Роль</span><select className={fieldClass} value={role} onChange={e=>setRole(e.target.value as typeof role)}><option value="dispatcher">Диспетчер</option><option value="courier">Курьер</option><option value="owner">Владелец</option></select></label>{role==='courier'&&<label className="block mb-4"><span className="label">Номер курьера</span><input type="number" min="1" className={fieldClass} value={driverId} onChange={e=>setDriverId(e.target.value)} placeholder="ID курьера"/></label>}<label className="block mb-5"><span className="label">Код доступа</span><input autoComplete="current-password" required type="password" className={fieldClass} value={password} onChange={e=>setPassword(e.target.value)} placeholder="demo"/></label>{login.isError&&<div className="rounded-lg bg-[#f8e4df] p-3 text-sm text-[#983e35] mb-4">Не удалось войти. Проверьте код доступа.</div>}<button className="btn btn-primary w-full" disabled={login.isPending}>{login.isPending?'Проверяем доступ…':'Продолжить'} <ArrowRight size={16}/></button><div className="mt-7 flex gap-2 items-start text-[11px] leading-relaxed text-[#89928b]"><ShieldCheck size={15} className="shrink-0"/>Демо-вход выключен на production-сервере по умолчанию.</div></form></div></div>;
}

function DashboardPage() {
  const { profile } = useServiceProfile();
  const params = useMemo(() => ({ serviceProfile: profile }), [profile]);
  const q = useGetDeliveryDashboard(params, { query: { queryKey: getGetDeliveryDashboardQueryKey(params) } });
  const dispatch = useGetDeliveryDispatch(params, { query: { queryKey: getGetDeliveryDispatchQueryKey(params) } });
  const tariffs = useGetDeliveryTariffs({ serviceProfile: profile });
  const [,setLocation] = useLocation();
  if(q.isLoading)return <AppShell><PageTitle kicker="Сводка смены" title="Сейчас в работе"/><SkeletonRows/></AppShell>;
  if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
  const d=q.data!;
  const cards=[{title:'Заказов сегодня',value:d.ordersToday,icon:ClipboardList,tone:'#e8eee7',sub:`${d.activeOrders} в работе`},{title:'Доставлено',value:d.deliveredToday,icon:CheckCircle2,tone:'#e2eee8',sub:`${d.onTimePercent}% вовремя`},{title:'Выручка смены',value:rub(d.revenueToday),icon:Banknote,tone:'#f4eadb',sub:`Собрать ${rub(d.cashToCollect)}`},{title:'Тара у клиентов',value:`${d.containerDebtUnits} шт.`,icon:Box,tone:'#e9e8df',sub:'возвратная упаковка'}];
  return <AppShell title="Обзор смены"><PageTitle kicker="Диспетчерская · Омск" title="Сегодня в работе" detail="Состояние маршрутов, заказов и кассы в одном месте." action={<button className="btn btn-primary" onClick={()=>setLocation('/dispatch')}><MapPin size={15}/> Открыть карту</button>}/>
    <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">{cards.map(({title,value,icon:Icon,tone,sub})=><div key={title} className="card p-5"><div className="flex justify-between items-center"><span className="text-xs font-semibold text-[#748079]">{title}</span><span className="w-9 h-9 rounded-xl grid place-items-center" style={{background:tone,color:'#315f57'}}><Icon size={17}/></span></div><div className="display font-extrabold text-[27px] mt-3">{value}</div><div className="text-[11px] text-[#78837e] mt-1">{sub}</div></div>)}</div>
    <div className="grid lg:grid-cols-[1.25fr_.75fr] gap-5 mt-5"><section className="card overflow-hidden"><div className="p-5 flex items-center justify-between"><div><div className="font-bold">Пульс доставки</div><div className="text-xs text-[#77847d] mt-1">{dispatch.data?.activeCount ?? d.activeOrders} активных заказов · {dispatch.data?.unassignedCount ?? 0} без курьера</div></div><Link href="/dispatch" className="text-xs text-[#28665c] font-bold no-underline flex gap-1 items-center">К диспетчерской <ArrowRight size={14}/></Link></div><div className="map-grid h-[240px] relative overflow-hidden"><CityMap center={[dispatch.data?.mapLatitude??54.9893,dispatch.data?.mapLongitude??73.3682]} orders={(dispatch.data?.orders??[]).slice(0,6)} drivers={(dispatch.data?.drivers??[]).slice(0,4)} onSelect={id=>setLocation(`/orders/${id}`)}/><div className="absolute bottom-3 left-4 z-[500] pointer-events-none text-[10px] bg-[#f9f7ef]/90 px-3 py-2 rounded-lg text-[#50635d]">OpenStreetMap · точки текущей смены</div></div></section>
      <section className="card p-5"><div className="flex justify-between items-start"><div><div className="font-bold">Требует внимания</div><div className="text-xs text-[#79847e] mt-1">Операционные сигналы</div></div><span className="status status-alert">{d.slaRiskCount} SLA-риск</span></div><div className="mt-4 divide-y divide-[#e9e6dd]"><div className="py-3 flex justify-between items-center text-sm"><div><b className="block text-xs">Заказы без назначения</b><span className="text-[11px] text-[#78847d]">Нужно добавить в маршрут</span></div><b className="mono text-[#a34b38]">{dispatch.data?.unassignedCount ?? 0}</b></div><div className="py-3 flex justify-between items-center text-sm"><div><b className="block text-xs">Опоздания под контролем</b><span className="text-[11px] text-[#78847d]">Проверьте окна доставки</span></div><b className="mono">{d.slaRiskCount}</b></div><div className="py-3 flex justify-between items-center text-sm"><div><b className="block text-xs">Собрать в кассу</b><span className="text-[11px] text-[#78847d]">Наличные курьеров</span></div><b className="mono">{rub(d.cashToCollect)}</b></div></div><Link href="/orders" className="btn btn-soft w-full mt-3">Все заказы <ArrowRight size={14}/></Link></section></div>
     <section className="card p-5 mt-5"><div className="flex justify-between mb-3"><div><div className="font-bold">Последние события</div><div className="text-xs text-[#79847e] mt-1">Журнал активности по текущей смене</div></div><Activity size={17} className="text-[#52736a]"/></div>{d.recentActivities?.length ? <div className="divide-y divide-[#e9e6dd]">{d.recentActivities.slice(0,6).map(a=><div key={a.id} className="py-3 flex gap-3 items-center"><span className="w-8 h-8 rounded-full bg-[#eef0e8] grid place-items-center text-[#54736b]"><Check size={14}/></span><div className="flex-1"><div className="text-xs font-semibold">{a.action}</div><div className="text-[11px] text-[#7a867f]">{a.details} · {a.actor}</div></div><time className="mono text-[10px] text-[#7e8982]">{new Date(a.createdAt).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}</time></div>)}</div>:<Empty text="За сегодня событий пока нет"/>}</section>
     <section className="card p-5 mt-5"><div className="flex flex-wrap justify-between gap-2 items-start mb-4"><div><div className="font-bold">Тарифы по зонам</div><div className="text-xs text-[#79847e] mt-1">Базовая цена и основные доплаты</div></div><span className="status status-neutral">{tariffs.isLoading?'Загрузка…':tariffs.data?.length?`${tariffs.data.length} зон`:'Тарифы не настроены'}</span></div>{tariffs.isLoading?<div className="skeleton h-16"/>:tariffs.isError?<LoadError retry={()=>tariffs.refetch()}/>:<div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">{tariffs.data?.map(t=><article key={t.district} className="rounded-xl bg-[#f3f3ed] p-4"><div className="flex justify-between gap-2"><b className="text-xs">{t.district}</b><b className="mono text-xs">{rub(t.basePrice)}</b></div><div className="grid grid-cols-3 gap-2 mt-3 text-[9px] text-[#78847d]"><span>Включено<br/><b className="text-[#405d56]">{t.includedWeightKg} кг</b></span><span>Доп. вес<br/><b className="text-[#405d56]">{rub(t.pricePerExtraKg)}/кг</b></span><span>Экспресс<br/><b className="text-[#405d56]">{rub(t.expressFee)}</b></span></div><div className="text-[9px] text-[#78847d] mt-2">Подъём на этаж: <b className="text-[#405d56]">{rub(t.floorFee)}</b></div></article>)}</div>}</section>
  </AppShell>;
}

function DispatchPage() {
  const { profile } = useServiceProfile();
  const [showAllProfiles,setShowAllProfiles]=useState(false);
  const params=useMemo(()=>({serviceProfile:showAllProfiles?undefined:profile}),[profile,showAllProfiles]);
  const q=useGetDeliveryDispatch(params,{query:{queryKey:getGetDeliveryDispatchQueryKey(params)}});
  const update=useUpdateDeliveryOrder(); const qc=useQueryClient(); const [selected,setSelected]=useState<number|null>(null);
  const assign=(orderId:number,driverId:number|null)=>update.mutate({orderId,data:{driverId}}, {onSuccess:()=>{qc.invalidateQueries({queryKey:getGetDeliveryDispatchQueryKey()});qc.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});}});
  if(q.isLoading)return <AppShell><PageTitle kicker="Распределение" title="Диспетчерская"/><SkeletonRows/></AppShell>;
  if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
  const data=q.data!;
  return <AppShell title="Карта и назначение"><PageTitle kicker="Распределение маршрутов" title="Диспетчерская" detail={`${showAllProfiles?'Все направления':SERVICE_PROFILES[profile].shortTitle} · ${data.orders.length} заказов · ${data.drivers.length} курьеров · ${data.unassignedCount} без назначения`} action={<button className="btn btn-outline" onClick={()=>q.refetch()}><RefreshCw size={15}/> Обновить</button>}/><div className="profile-filter mb-4" role="group" aria-label="Фильтр профиля заказов"><button className={!showAllProfiles?'selected':''} onClick={()=>setShowAllProfiles(false)}>Профиль: {SERVICE_PROFILES[profile].shortTitle}</button><button className={showAllProfiles?'selected':''} onClick={()=>setShowAllProfiles(true)}>Все заказы</button></div>
    <div className="grid xl:grid-cols-[1fr_340px] gap-5"><div className="card overflow-hidden"><div className="map-grid h-[390px] relative"><CityMap center={[data.mapLatitude,data.mapLongitude]} orders={data.orders} drivers={data.drivers} selectedOrderId={selected??undefined} onSelect={setSelected}/><div className="absolute top-4 left-4 z-[500] pointer-events-none rounded-xl bg-[#f9f7ef]/90 p-3 text-xs"><b>Омск · текущая смена</b><div className="text-[#77847d] mt-1">Курьеры и адреса заказов · OSM</div></div></div><div className="p-4 border-t border-[#e7e5dc] flex flex-wrap justify-between gap-3 items-center"><div className="text-xs text-[#748079]"><span className="inline-block w-2 h-2 rounded-full bg-[#22665d] mr-1"/>Нажмите на точку, чтобы выбрать заказ</div><div className="flex gap-2"><button className="btn btn-outline" onClick={()=>setSelected(null)}>Сбросить выбор</button><button className="btn btn-primary" onClick={()=>q.refetch()}><RefreshCw size={14}/> Синхронизировать</button></div></div></div>
      <div className="space-y-4"><section className="card p-4"><div className="flex justify-between"><b className="text-sm">Курьеры</b><span className="text-[10px] text-[#77847d]">{data.drivers.length} на линии</span></div><div className="mt-3 space-y-2">{data.drivers.map(d=><div key={d.id} className="rounded-xl bg-[#f2f2eb] p-3"><div className="flex justify-between"><b className="text-xs">{d.name}</b><span className="status status-active">{d.status}</span></div><div className="text-[10px] text-[#77847d] mt-1">{d.vehicle} · {d.stopCount}/{d.maxStops} точек</div><div className="h-1.5 bg-[#d9ded5] rounded mt-2 overflow-hidden"><div className="h-full bg-[#438175] rounded" style={{width:`${Math.min(100,d.assignedWeightKg/Math.max(1,d.capacityKg)*100)}%`}}/></div><div className="text-[9px] mt-1 text-[#7d8881]">{d.assignedWeightKg} / {d.capacityKg} кг · {d.estimatedMinutes} мин</div></div>)}</div></section>
      <section className="card p-4"><b className="text-sm">Заказы без курьера</b><div className="mt-3 space-y-3">{data.orders.filter(o=>!o.driverId).slice(0,5).map(o=><div key={o.id} className="border-t border-[#e9e6dd] pt-3"><div className="flex justify-between"><b className="text-xs">{o.orderNumber}</b><span className="text-[10px] mono">{o.timeWindow}</span></div><div className="text-[10px] text-[#7a867f] mt-1">{o.district} · {o.address}</div><select aria-label={`Назначить курьера заказу ${o.orderNumber}`} className={`${fieldClass} mt-2 !py-2 text-xs`} value="" onChange={e=>assign(o.id,Number(e.target.value))}><option value="">Назначить курьера…</option>{data.drivers.map(d=><option key={d.id} value={d.id}>{d.name} · {d.stopCount}/{d.maxStops}</option>)}</select></div>)}{data.unassignedCount===0&&<Empty text="Все заказы назначены"/>}</div></section></div></div>
    {selected&&<div className="card p-4 mt-5 flex flex-wrap items-center gap-3"><div className="flex-1"><b className="text-sm">Заказ #{data.orders.find(o=>o.id===selected)?.orderNumber}</b><div className="text-xs text-[#77847d] mt-1">{data.orders.find(o=>o.id===selected)?.address}</div></div><select aria-label="Назначить выбранный заказ" className={`${fieldClass} max-w-[230px]`} value={data.orders.find(o=>o.id===selected)?.driverId ?? ''} onChange={e=>assign(selected,e.target.value?Number(e.target.value):null)}><option value="">Без курьера</option>{data.drivers.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select><button className="btn btn-soft" onClick={()=>setSelected(null)}>Готово</button></div>}
  </AppShell>;
}

function OrdersPage() {
 const { profile } = useServiceProfile();
 const [showAllProfiles,setShowAllProfiles]=useState(false);
 const [search,setSearch]=useState(''); const [status,setStatus]=useState(''); const params=useMemo<GetDeliveryOrdersParams>(()=>({query:search||undefined,status:status as OrderStatus||undefined,serviceProfile:showAllProfiles?undefined:profile}),[search,status,profile,showAllProfiles]);
 const q=useGetDeliveryOrders(params,{query:{queryKey:getGetDeliveryOrdersQueryKey(params)}}); const [showForm,setShowForm]=useState(false); const [,setLocation]=useLocation();
 return <AppShell title="Реестр заказов"><PageTitle kicker="Все доставки" title="Заказы" detail="Поиск, статус и быстрое создание доставки." action={<button className="btn btn-primary" onClick={()=>setShowForm(v=>!v)}><Plus size={16}/> Новый заказ</button>}/>
  <div className="card p-4 mb-4 flex flex-wrap gap-3 items-center"><div className="profile-filter" role="group" aria-label="Фильтр профиля заказов"><button className={!showAllProfiles?'selected':''} onClick={()=>setShowAllProfiles(false)}>Профиль: {SERVICE_PROFILES[profile].shortTitle}</button><button className={showAllProfiles?'selected':''} onClick={()=>setShowAllProfiles(true)}>Все заказы</button></div><div className="relative flex-1 min-w-[210px]"><Search className="absolute left-3 top-3 text-[#8a958d]" size={16}/><input className={`${fieldClass} pl-10`} value={search} onChange={e=>setSearch(e.target.value)} placeholder="Номер, клиент, адрес или телефон"/></div><select aria-label="Фильтр по статусу" className={`${fieldClass} max-w-[220px]`} value={status} onChange={e=>setStatus(e.target.value)}><option value="">Все статусы</option>{Object.entries(statusText).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select><button className="btn btn-outline" onClick={()=>q.refetch()}><Filter size={15}/> Обновить</button></div>
  {showForm&&<QuickOrderForm onClose={()=>setShowForm(false)}/>}
  <div className="card overflow-hidden">{q.isLoading?<SkeletonRows/>:q.isError?<LoadError retry={()=>q.refetch()}/>:!q.data?.length?<Empty text="Заказы не найдены. Измените фильтры или создайте заказ."/>:<div className="overflow-x-auto"><table className="w-full text-left min-w-[780px]"><thead className="bg-[#f0f0e9] text-[10px] uppercase tracking-wider text-[#77837c]"><tr>{['Заказ / клиент','Адрес','Окно','Статус','Курьер','Сумма'].map(x=><th className="px-4 py-3 font-bold" key={x}>{x}</th>)}</tr></thead><tbody>{q.data.map(o=><tr key={o.id} className="border-t border-[#ebe8df] hover:bg-[#faf9f4] cursor-pointer" onClick={()=>setLocation(`/orders/${o.id}`)}><td className="px-4 py-4"><b className="text-xs">{o.orderNumber}</b><div className="text-[11px] text-[#77837c] mt-1">{o.customerName} · {o.customerPhone}</div><div className="text-[10px] font-bold mt-1" style={{color:SERVICE_PROFILES[o.serviceProfile].primary}}>{SERVICE_PROFILES[o.serviceProfile].shortTitle}</div></td><td className="px-4 py-4 text-xs"><div>{o.address}</div><div className="text-[10px] text-[#77837c] mt-1">{o.district}</div></td><td className="px-4 py-4 text-xs mono">{o.timeWindow}</td><td className="px-4 py-4"><span className={`status ${statusClass(o.status)}`}>{statusText[o.status]??o.status}</span></td><td className="px-4 py-4 text-xs">{o.driverName??<span className="text-[#aa5a42]">Не назначен</span>}</td><td className="px-4 py-4 text-xs font-bold mono">{rub(o.total)}</td></tr>)}</tbody></table></div>}</div>
 </AppShell>;
}

function QuickOrderForm({onClose}:{onClose:()=>void}) {
 const { profile } = useServiceProfile();
 const profileConfig = SERVICE_PROFILES[profile];
 const create=useCreateDeliveryOrder(); const qc=useQueryClient();
 const [f,setF]=useState({customerName:'',customerPhone:'',district:'Центральный округ',address:'',cargoType:profileConfig.cargoTypes[0].value as CargoType,weightKg:'2',volumeM3:'0.02',total:'250',latitude:'54.99',longitude:'73.37',timeWindow:profileConfig.timeWindows[0]});
 useEffect(()=>setF(current=>({...current,cargoType:profileConfig.cargoTypes[0].value as CargoType,timeWindow:profileConfig.timeWindows[0]})),[profile,profileConfig]);
 const change=(k:string,v:string)=>setF(x=>({...x,[k]:v}));
 const submit=(e:FormEvent)=>{e.preventDefault();create.mutate({data:{...f,express:profile==='flowers',serviceProfile:profile,profileDetails:{subscriptionDays:0,temperatureControlled:profile==='farm',returnBag:profile==='meals',giftMessage:'',manualCarry:false},weightKg:Number(f.weightKg),volumeM3:Number(f.volumeM3),total:Number(f.total),latitude:Number(f.latitude),longitude:Number(f.longitude)}},{onSuccess:()=>{qc.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});qc.invalidateQueries({queryKey:getGetDeliveryDispatchQueryKey()});onClose();}})};
 return <form className="card p-5 mb-4" onSubmit={submit}><div className="flex justify-between mb-4"><div><b>Новый заказ</b><div className="text-xs text-[#78847d] mt-1">{profileConfig.title}</div></div><IconButton title="Закрыть форму" onClick={onClose}><X size={16}/></IconButton></div><div className="grid sm:grid-cols-3 gap-3">{[['customerName','Имя клиента'],['customerPhone','Телефон'],['district','Район'],['address','Адрес'],['weightKg','Вес, кг'],['total','Стоимость'],['latitude','Широта'],['longitude','Долгота'],['timeWindow','Временное окно']].map(([k,l])=><label key={k}><span className="label">{l}</span><input required className={fieldClass} value={f[k as keyof typeof f]} onChange={e=>change(k,e.target.value)}/></label>)}<label><span className="label">Тип доставки</span><select className={fieldClass} value={f.cargoType} onChange={e=>change('cargoType',e.target.value)}>{profileConfig.cargoTypes.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}</select></label></div><div className="flex justify-end mt-4"><button className="btn btn-primary" disabled={create.isPending}>{create.isPending?'Создаём…':'Создать заказ'} <Plus size={15}/></button></div>{create.isError&&<p className="text-sm text-red-700">Не удалось создать заказ.</p>}</form>;
}

function OrderDetailPage() {
 const p=useParams<{id:string}>(); const id=Number(p.id); const q=useGetDeliveryOrder(id,{query:{enabled:Number.isFinite(id),queryKey:getGetDeliveryOrderQueryKey(id)}}); const update=useUpdateDeliveryOrder(); const status=useUpdateDeliveryOrderStatus(); const payment=useRecordDeliveryPayment(); const upload=useUploadDeliveryProof(); const repeat=useRepeatDeliveryOrder(); const movement=useCreateDeliveryContainerMovement(); const session=useGetDeliverySession(); const qc=useQueryClient();
 const proofQuery=useGetDeliveryStaffProof(id,{query:{enabled:!!q.data?.proof,queryKey:getGetDeliveryStaffProofQueryKey(id)}});
 const proofPhotoUrl=useMemo(()=>proofQuery.data?URL.createObjectURL(proofQuery.data):null,[proofQuery.data]);
 useEffect(()=>()=>{if(proofPhotoUrl)URL.revokeObjectURL(proofPhotoUrl)},[proofPhotoUrl]);
 const [method,setMethod]=useState<'cash'|'sbp'|'terminal'>('cash'); const [amount,setAmount]=useState(''); const [file,setFile]=useState<File|null>(null); const [fileError,setFileError]=useState(''); const [containers,setContainers]=useState({issued:'0',returned:'0'});
 const refresh=()=>{qc.invalidateQueries({queryKey:getGetDeliveryOrderQueryKey(id)});qc.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});qc.invalidateQueries({queryKey:getGetDeliveryDashboardQueryKey()});qc.invalidateQueries({queryKey:getGetDeliveryStaffProofQueryKey(id)});qc.invalidateQueries({queryKey:getGetDeliveryContainersQueryKey()});};
 if(q.isLoading)return <AppShell><SkeletonRows/></AppShell>; if(q.isError||!q.data)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
  const d=q.data,o=d.order,role=session.data?.user?.role,profileConfig=SERVICE_PROFILES[o.serviceProfile]; const next=(s:OrderStatus)=>status.mutate({orderId:id,data:{status:s}},{onSuccess:refresh});
 return <AppShell title={`Заказ ${o.orderNumber}`}><div className="mb-5"><Link href="/orders" className="text-xs text-[#52736a] no-underline flex items-center gap-1"><ArrowLeft size={14}/> К списку заказов</Link></div><PageTitle kicker={`${profileConfig.shortTitle} · заказ ${o.orderNumber}`} title={o.customerName} detail={`${o.address}, ${o.district}`} action={<span className={`status ${statusClass(o.status)}`}>{statusText[o.status]}</span>}/>
  <div className="grid lg:grid-cols-[1.1fr_.9fr] gap-5">
    <div className="space-y-5">
      <section className="card p-5">
        <div className="flex justify-between items-start">
          <div>
            <div className="text-xs text-[#748079]">Профиль доставки</div>
            <b className="display text-2xl">{profileConfig.shortTitle}</b>
            <div className="text-xs mt-1" style={{color:profileConfig.primary}}>{o.timeWindow}</div>
          </div>
          <div className="text-right">
            <div className="text-xs text-[#748079]">К оплате</div>
            <b className="display text-2xl">{rub(o.total)}</b>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5">
          <Fact label="Телефон" value={o.customerPhone}/>
          <Fact label="Груз" value={cargoText[o.cargoType]}/>
          <Fact label="Вес" value={`${o.weightKg} кг`}/>
          <Fact label="Объём" value={`${o.volumeM3} м³`}/>
          {o.serviceProfile === 'flowers' && Boolean(o.profileDetails.giftMessage) && (
            <Fact label="Открытка" value={String(o.profileDetails.giftMessage)} />
          )}
          {o.serviceProfile === 'flowers' && Boolean(o.profileDetails.slaDeadlineAt) && (
            <Fact label="Дедлайн SLA" value={new Date(String(o.profileDetails.slaDeadlineAt)).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Omsk'})} />
          )}
        </div>
        <div className="border-t border-[#e9e6dd] mt-5 pt-4 flex flex-wrap gap-2">
          <a className="btn btn-soft" href={`tel:${o.customerPhone}`}><Phone size={14}/> Позвонить</a>
          {o.status==='new'&&role!=='courier'&&<button className="btn btn-primary" onClick={()=>next(DeliveryOrderStatus.assigned)}>Назначить / принять</button>}
          {o.status==='assigned'&&<button className="btn btn-primary" onClick={()=>next(DeliveryOrderStatus.in_transit)}>В путь</button>}
          {o.status==='in_transit'&&<button className="btn btn-primary" onClick={()=>next(DeliveryOrderStatus.at_location)}>На адресе</button>}
          {o.status==='at_location'&&<button className="btn btn-primary" onClick={()=>next(DeliveryOrderStatus.delivered)}>{o.serviceProfile==='flowers'?'Завершить с фото':'Завершить доставку'}</button>}
          {role!=='courier'&&<button className="btn btn-outline" disabled={repeat.isPending} onClick={()=>repeat.mutate({orderId:id},{onSuccess:()=>qc.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()})})}><RefreshCw size={14}/> Повторить заказ</button>}
        </div>
      </section>
 <section className="card p-5"><div className="font-bold mb-4">История заказа</div>{d.timeline.map((t,i)=><div key={`${t.timestamp}-${i}`} className="flex gap-3 pb-4 last:pb-0"><div className="flex flex-col items-center"><span className={`w-7 h-7 rounded-full grid place-items-center ${i===0?'bg-[#dfece4] text-[#287064]':'bg-[#eff0e9] text-[#81908a]'}`}><Check size={13}/></span>{i<d.timeline.length-1&&<span className="w-px flex-1 bg-[#dedfd5] mt-1"/>}</div><div className="flex-1"><div className="flex justify-between gap-3"><b className="text-xs">{t.label}</b><time className="mono text-[10px] text-[#849089]">{new Date(t.timestamp).toLocaleString('ru-RU',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})}</time></div>{t.note&&<div className="text-[11px] text-[#78847d] mt-1">{t.note}</div>}</div></div>)}</section></div>
 <div className="space-y-5"><section className="card p-5"><div className="font-bold mb-4">Оплата</div><div className="space-y-2">{d.payments.map(p=><div key={p.id} className="flex justify-between text-xs border-b border-[#efede5] pb-2"><span>{p.method==='cash'?'Наличные':p.method==='sbp'?'СБП':'Терминал'} · {new Date(p.collectedAt).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}</span><b>{rub(p.amount)}</b></div>)}{!d.payments.length&&<div className="text-xs text-[#839089]">Платежи ещё не внесены</div>}</div><form className="grid grid-cols-[1fr_1fr_auto] gap-2 mt-4" onSubmit={e=>{e.preventDefault();payment.mutate({orderId:id,data:{amount:Number(amount),method}},{onSuccess:refresh});}}><input required min="1" type="number" className={fieldClass} placeholder="Сумма" value={amount} onChange={e=>setAmount(e.target.value)}/><select className={fieldClass} value={method} onChange={e=>setMethod(e.target.value as typeof method)}><option value="cash">Наличные</option><option value="sbp">СБП</option><option value="terminal">Терминал</option></select><button className="btn btn-primary" disabled={payment.isPending} aria-label="Записать оплату"><Check size={16}/></button></form></section>
  {o.serviceProfile==='cargo'&&o.driverId&&<PdfAction id={o.driverId} kind="waybill"/>}
  <section className="card p-5"><div className="flex justify-between"><div><div className="font-bold">Подтверждение вручения</div><div className="text-xs text-[#79847d] mt-1">{d.proof?'Фото сохранено':'Фотография у двери или получателя'}</div></div><ShieldCheck size={18} className="text-[#4c7569]"/></div>{d.proof&&(proofPhotoUrl?<img src={proofPhotoUrl} alt="Фото подтверждения доставки" className="w-full h-40 object-cover rounded-xl mt-4"/>:<div className="rounded-xl bg-[#f1f2eb] p-4 mt-4 text-xs text-[#75827b]">{proofQuery.isError?'Не удалось загрузить фото.': 'Загружаем сохранённое фото…'}</div>)}<label className="btn btn-soft mt-4 cursor-pointer w-full"><Plus size={15}/>{file?.name??'Добавить фото подтверждения'}<input className="hidden" type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>{const nextFile=e.target.files?.[0]??null;if(nextFile&&nextFile.size>8*1024*1024){setFile(null);setFileError('Размер фото не должен превышать 8 МБ.');}else{setFile(nextFile);setFileError('');}}}/></label>{fileError&&<p className="text-xs text-red-700 mt-2">{fileError}</p>}{upload.isError&&<p className="text-xs text-red-700 mt-2">Не удалось загрузить фото. Проверьте формат и размер файла.</p>}<button disabled={!file||upload.isPending} className="btn btn-primary mt-2 w-full" onClick={()=>file&&upload.mutate({orderId:id,data:{file}},{onSuccess:refresh})}>{upload.isPending?'Загружаем фото…':'Загрузить фото'}</button></section>
  {role!=='courier'&&<section className="card p-5"><div className="font-bold mb-3">Назначение курьера</div><div className="flex gap-2"><input className={fieldClass} type="number" min="1" placeholder="ID курьера" id="assign-driver"/><button className="btn btn-primary" onClick={()=>{const input=document.getElementById('assign-driver') as HTMLInputElement;update.mutate({orderId:id,data:{driverId:Number(input.value)}},{onSuccess:refresh});}}>Назначить</button></div>{o.driverName&&<div className="text-xs text-[#748079] mt-2">Сейчас: {o.driverName}</div>}</section>}
  <section className="card p-5"><div className="font-bold mb-3">{profileConfig.packaging}</div><p className="text-xs text-[#79847d]">Запишите выдачу или возврат упаковки по этому заказу.</p><div className="grid grid-cols-2 gap-3 mt-3"><label><span className="label">Выдано, ед.</span><input min="0" max="100" type="number" className={fieldClass} value={containers.issued} onChange={e=>setContainers(v=>({...v,issued:e.target.value}))}/></label><label><span className="label">Возвращено, ед.</span><input min="0" max="100" type="number" className={fieldClass} value={containers.returned} onChange={e=>setContainers(v=>({...v,returned:e.target.value}))}/></label></div><button className="btn btn-primary mt-4 w-full" disabled={movement.isPending||Number(containers.issued)+Number(containers.returned)===0} onClick={()=>movement.mutate({data:{orderId:id,issued:Number(containers.issued),returned:Number(containers.returned),note:null}},{onSuccess:()=>{qc.invalidateQueries({queryKey:getGetDeliveryContainersQueryKey()});setContainers({issued:'0',returned:'0'});}})}>{movement.isPending?'Сохраняем…':'Записать движение упаковки'}</button>{movement.isError&&<p className="text-xs text-red-700 mt-2">Не удалось записать движение. Проверьте заказ и остаток упаковки.</p>}</section></div></div></AppShell>;
}
function Fact({label,value}:{label:string;value:string}){return <div className="rounded-lg bg-[#f2f2ec] p-3"><div className="text-[9px] uppercase tracking-wider text-[#7a867f]">{label}</div><div className="fact-value text-xs font-semibold mt-1">{value}</div></div>}

function CourierPage() {
 const q=useGetDeliveryCourierRoute();const change=useUpdateDeliveryOrderStatus();const close=useCloseDeliveryShift();const session=useGetDeliverySession();const [note,setNote]=useState('');
 if(q.isLoading)return <AppShell title="Мой маршрут"><PageTitle kicker="Курьерская смена" title="Мой маршрут"/><SkeletonRows/></AppShell>; if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
 const route=q.data!;const active=route.stops.find(s=>!['delivered','cancelled','returned'].includes(s.status));const update=(id:number,s:OrderStatus)=>change.mutate({orderId:id,data:{status:s,latitude:route.driver.latitude,longitude:route.driver.longitude}},{onSuccess:()=>{queryClient.invalidateQueries({queryKey:getGetDeliveryCourierRouteQueryKey()});queryClient.invalidateQueries({queryKey:getGetDeliveryDashboardQueryKey()});queryClient.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});}});
 const download=(blob:Blob|undefined,name:string)=>{if(!blob)return;const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);};
 return <AppShell title="Маршрут курьера"><PageTitle kicker="Мобильный маршрут" title="Мой маршрут" detail={`${route.driver.name} · ${route.driver.vehicle} · ${route.totalStops} точек`} action={<span className="status status-active">На линии</span>}/>
   {active&&<section className="rounded-2xl bg-[#20383c] text-[#f3f0e7] p-5 md:p-7 mb-5"><div className="flex justify-between items-start"><div><div className="text-[10px] uppercase tracking-[.18em] text-[#afc1b7]">Следующая точка · {active.stopNumber} из {route.totalStops}</div><h2 className="display text-2xl md:text-3xl font-extrabold mt-2">{active.address}</h2><div className="text-sm text-[#bdc9c2] mt-2">{active.customerName} · {active.district}</div></div><div className="text-right"><div className="text-[10px] text-[#adc0b6] uppercase">Окно</div><b className="mono text-lg">{active.timeWindow}</b></div></div><div className="flex flex-wrap gap-2 mt-6"><a className="btn btn-accent" href={`https://yandex.ru/maps/?pt=${active.longitude},${active.latitude}&z=16&l=map`} target="_blank" rel="noreferrer"><Navigation size={15}/> Навигация</a><Link className="btn btn-outline !text-[#f3f0e7] !border-[#67817a]" href={`/orders/${active.orderId}`}>Открыть заказ</Link>{active.status==='assigned'&&<button className="btn btn-primary" disabled={change.isPending} onClick={()=>update(active.orderId,DeliveryOrderStatus.in_transit)}>Начать маршрут <ArrowRight size={15}/></button>}{active.status==='in_transit'&&<button className="btn btn-primary" disabled={change.isPending} onClick={()=>update(active.orderId,DeliveryOrderStatus.at_location)}>Я на месте <MapPin size={15}/></button>}{active.status==='at_location'&&<><button className="btn btn-primary" disabled={change.isPending} onClick={()=>update(active.orderId,DeliveryOrderStatus.delivered)}>Вручено <Check size={15}/></button><button className="btn btn-outline !text-[#f3f0e7] !border-[#67817a]" onClick={()=>update(active.orderId,DeliveryOrderStatus.no_answer)}>Не ответили</button></>}</div></section>}
 <section className="card p-4 md:p-5"><div className="flex justify-between items-center mb-4"><div><div className="font-bold">Порядок точек</div><div className="text-xs text-[#7a867f] mt-1">{route.estimatedDistanceKm} км · около {route.estimatedMinutes} минут</div></div><div className="flex gap-2"><button className="btn btn-outline text-xs" onClick={()=>window.print()}><FileText size={14}/> Печать</button></div></div>
 {route.stops.length? <div className="space-y-3">{route.stops.map((s,i)=><article key={s.orderId} className={`rounded-xl border p-4 ${s.orderId===active?.orderId?'border-[#69a091] bg-[#f3f7f1]':'border-[#e5e3da] bg-[#fcfbf7]'}`}><div className="flex gap-3"><div className={`shrink-0 w-8 h-8 rounded-full grid place-items-center font-bold text-xs ${s.status==='delivered'?'bg-[#dcebe2] text-[#3f705f]':'bg-[#e8ece5] text-[#456760]'}`}>{s.status==='delivered'?<Check size={14}/>:s.stopNumber}</div><div className="flex-1 min-w-0"><div className="flex flex-wrap justify-between gap-2"><b className="text-sm">{s.customerName}</b><span className={`status ${statusClass(s.status)}`}>{statusText[s.status]}</span></div><div className="text-xs text-[#596c66] mt-1">{s.address} · {s.district}</div><div className="flex flex-wrap gap-4 text-[10px] text-[#7b8880] mt-2"><span className="mono"><Clock3 size={12} className="inline mr-1"/>{s.timeWindow}</span><span>{cargoText[s.cargoType]} · {s.weightKg} кг</span><span>{SERVICE_PROFILES[s.serviceProfile].shortTitle}</span><span>{rub(s.total)}</span>{s.containersIssued>0&&<span><Box size={12} className="inline mr-1"/>{s.containersIssued} ед. выдать · {s.containersReturned} вернуть</span>}</div>{s.comment&&<div className="mt-2 text-[11px] text-[#9a6142]">{s.comment}</div>}</div></div></article>)}</div>:<Empty text="Маршрут на сегодня пока не назначен"/>}</section>
 <section className="grid sm:grid-cols-2 gap-4 mt-5"><PdfAction id={route.driver.id} kind="route"/><PdfAction id={route.driver.id} kind="waybill"/></section>
 <section className="card p-5 mt-5"><div className="flex justify-between items-center"><div><b>Завершить смену</b><div className="text-xs text-[#79847d] mt-1">Передайте наличные и зафиксируйте сдачу.</div></div><HandCoins size={19} className="text-[#50776b]"/></div><div className="grid sm:grid-cols-[1fr_1fr_auto] gap-3 mt-4"><input type="number" min="0" className={fieldClass} placeholder={`Наличные, ориентир ${rub(route.driver.cashCollected)}`} id="cash-count"/><input className={fieldClass} placeholder="Комментарий к смене" value={note} onChange={e=>setNote(e.target.value)}/><button className="btn btn-primary" disabled={close.isPending} onClick={()=>{const actualCash=Number((document.getElementById('cash-count') as HTMLInputElement).value||0);close.mutate({driverId:session.data?.user?.driverId??route.driver.id,data:{actualCash,note:note||null}},{onSuccess:()=>queryClient.invalidateQueries({queryKey:getGetDeliveryReconciliationQueryKey()})});}}>{close.isPending?'Закрываем…':'Сдать кассу'}</button></div></section>
 </AppShell>;
}

function PdfAction({id,kind}:{id:number;kind:'route'|'waybill'}) {
 const query=kind==='route'?useGetDeliveryRouteSheet(id,{query:{enabled:false,queryKey:['delivery-route-sheet',id]}}):useGetDeliveryWaybill(id,{query:{enabled:false,queryKey:['delivery-waybill',id]}});
 const [busy,setBusy]=useState(false);
 const run=async()=>{setBusy(true);try{const result=await query.refetch();if(result.data){const url=URL.createObjectURL(result.data);const a=document.createElement('a');a.href=url;a.download=kind==='route'?'маршрут-курьера.pdf':'путевой-лист-ттн.pdf';a.click();URL.revokeObjectURL(url);}}finally{setBusy(false)}};
 return <button className="card p-4 text-left flex gap-3 items-center hover:bg-[#f2f3ed] cursor-pointer" onClick={run} disabled={busy}><span className="w-10 h-10 rounded-xl bg-[#e6eee6] text-[#35655c] grid place-items-center"><Download size={18}/></span><span><b className="block text-sm">{busy?'Готовим документ…':kind==='route'?'Маршрутный лист':'Путевой лист / ТТН'}</b><span className="text-[10px] text-[#78847d]">Скачать PDF для смены</span></span></button>;
}

function FinancePage() {
 const q=useGetDeliveryReconciliation();const close=useCloseDeliveryShift();const session=useGetDeliverySession();const [cash,setCash]=useState<Record<number,string>>({});
 if(q.isLoading)return <AppShell><PageTitle kicker="Касса" title="Сверка смены"/><SkeletonRows/></AppShell>;if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
 const d=q.data!;
 return <AppShell title="Касса и сверка"><PageTitle kicker="Финансовый контроль" title="Сверка смены" detail="Свод по способам оплаты и сдаче наличных от курьеров." action={<button className="btn btn-outline" onClick={()=>q.refetch()}><RefreshCw size={15}/> Обновить</button>}/>
 <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">{[{label:'Наличные',value:d.cashReceived,icon:Banknote},{label:'СБП',value:d.sbpReceived,icon:ArrowDownLeft},{label:'Терминал',value:d.terminalReceived,icon:Wallet},{label:'Всего принято',value:d.totalReceived,icon:HandCoins}].map(k=><div key={k.label} className="card p-5"><div className="flex justify-between text-xs text-[#78847d]"><span>{k.label}</span><k.icon size={17} className="text-[#53776c]"/></div><div className="display text-2xl font-extrabold mt-3">{rub(k.value)}</div></div>)}</div>
 <div className="grid lg:grid-cols-[1.35fr_.65fr] gap-5 mt-5"><section className="card overflow-hidden"><div className="p-5"><b>Сдача курьеров</b><div className="text-xs text-[#78847d] mt-1">Подтвердите фактическую сумму и закройте смену.</div></div>{d.settlements.length?<div className="overflow-x-auto"><table className="w-full text-left min-w-[700px]"><thead className="bg-[#f0f0e9] text-[10px] uppercase tracking-wider text-[#77837c]"><tr>{['Курьер','Наличные','СБП / терминал','К выплате','В кассу','Статус'].map(x=><th key={x} className="px-4 py-3">{x}</th>)}</tr></thead><tbody>{d.settlements.map(s=><tr key={s.driverId} className="border-t border-[#eae7df]"><td className="px-4 py-4 text-xs font-semibold">{s.driverName}</td><td className="px-4 py-4 text-xs mono">{rub(s.cashReceived)}</td><td className="px-4 py-4 text-xs mono">{rub(s.sbpReceived+s.terminalReceived)}</td><td className="px-4 py-4 text-xs mono">{rub(s.payout)}</td><td className="px-4 py-4 text-xs mono font-bold">{rub(s.cashDue)}</td><td className="px-4 py-4">{s.closed?<span className="status status-done">Закрыта</span>:<div className="flex gap-2"><input aria-label={`Фактическая наличность ${s.driverName}`} className={`${fieldClass} max-w-[110px] !py-2 mono`} placeholder={String(s.cashDue)} value={cash[s.driverId]??''} onChange={e=>setCash(c=>({...c,[s.driverId]:e.target.value}))}/><button className="btn btn-primary !py-2" disabled={close.isPending} onClick={()=>close.mutate({driverId:s.driverId,data:{actualCash:Number(cash[s.driverId]??s.cashDue)}},{onSuccess:()=>q.refetch()})}><Check size={14}/> Сверить</button></div>}</td></tr>)}</tbody></table></div>:<Empty text="Сдач за текущую смену пока нет"/>}</section>
 <div className="space-y-5"><section className="card p-5"><div className="text-xs text-[#77847e]">Денег в кассу</div><div className="display text-3xl font-extrabold mt-2">{rub(d.cashToCashbox)}</div><div className="border-t border-[#e9e6dd] mt-4 pt-4 flex justify-between text-xs"><span>Выплаты курьерам</span><b>{rub(d.courierPayout)}</b></div></section><section className="card p-5"><div className="font-bold text-sm">Контроль поступлений</div><div className="space-y-4 mt-4">{[['Наличные',d.cashReceived],['СБП',d.sbpReceived],['Терминал',d.terminalReceived]].map(([label,value])=><div key={String(label)}><div className="flex justify-between text-xs mb-1"><span>{label}</span><b>{rub(Number(value))}</b></div><div className="h-2 rounded bg-[#ecebe2]"><div className="h-full bg-[#4f8478] rounded" style={{width:`${d.totalReceived?Math.max(3,Number(value)/d.totalReceived*100):0}%`}}/></div></div>)}</div></section></div></div></AppShell>;
}

function ContainersPage() {
 const { profile }=useServiceProfile();const profileConfig=SERVICE_PROFILES[profile];
 const q=useGetDeliveryContainers({serviceProfile:profile});const movement=useCreateDeliveryContainerMovement();const [form,setForm]=useState({orderId:'',issued:'0',returned:'0',note:''});
 const submit=(e:FormEvent)=>{e.preventDefault();movement.mutate({data:{orderId:Number(form.orderId),issued:Number(form.issued),returned:Number(form.returned),note:form.note||null}},{onSuccess:()=>{queryClient.invalidateQueries({queryKey:getGetDeliveryContainersQueryKey()});setForm({orderId:'',issued:'0',returned:'0',note:''});}})};
 if(q.isLoading)return <AppShell><SkeletonRows/></AppShell>;if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
 const total=q.data?.reduce((a,b)=>a+b.debt,0)??0;
 return <AppShell title="Возвратная тара"><PageTitle kicker="Оборотная упаковка" title={profileConfig.packaging} detail={`Остатки и возвраты для профиля «${profileConfig.shortTitle}».`} action={<span className="status status-new">{total} единиц на возврате</span>}/>
 <div className="grid lg:grid-cols-[1fr_330px] gap-5"><section className="card overflow-hidden"><div className="p-5"><b>Клиенты с остатком</b><div className="text-xs text-[#78847d] mt-1">Сверяйте тару при доставке и возврате заказа.</div></div>{q.data?.length?<div className="overflow-x-auto"><table className="w-full min-w-[650px] text-left"><thead className="bg-[#f0f0e9] text-[10px] uppercase tracking-wider text-[#77837c]"><tr>{['Клиент','Телефон','Выдано','Возвращено','Долг','Последний заказ'].map(x=><th key={x} className="px-4 py-3">{x}</th>)}</tr></thead><tbody>{q.data.map(r=><tr key={r.customerId} className="border-t border-[#eae7df]"><td className="px-4 py-4 text-xs font-semibold">{r.customerName}</td><td className="px-4 py-4 text-xs">{r.phone}</td><td className="px-4 py-4 mono text-xs">{r.issued}</td><td className="px-4 py-4 mono text-xs">{r.returned}</td><td className="px-4 py-4"><span className={`status ${r.debt?'status-alert':'status-done'}`}>{r.debt} шт.</span></td><td className="px-4 py-4 text-xs">{r.lastOrderNumber??'—'}</td></tr>)}</tbody></table></div>:<Empty text="Задолженностей по таре нет"/>}</section>
 <form className="card p-5 h-fit" onSubmit={submit}><div className="w-10 h-10 rounded-xl bg-[#e8eee6] text-[#456d63] grid place-items-center mb-4"><Box size={18}/></div><b>Записать движение</b><p className="text-xs text-[#7a867f]">Фиксация выдачи или возврата привязана к заказу.</p><label className="block mt-4"><span className="label">ID заказа</span><input required min="1" type="number" className={fieldClass} value={form.orderId} onChange={e=>setForm(f=>({...f,orderId:e.target.value}))}/></label><div className="grid grid-cols-2 gap-3 mt-3"><label><span className="label">Выдано</span><input min="0" type="number" className={fieldClass} value={form.issued} onChange={e=>setForm(f=>({...f,issued:e.target.value}))}/></label><label><span className="label">Возвращено</span><input min="0" type="number" className={fieldClass} value={form.returned} onChange={e=>setForm(f=>({...f,returned:e.target.value}))}/></label></div><label className="block mt-3"><span className="label">Комментарий</span><input className={fieldClass} value={form.note} onChange={e=>setForm(f=>({...f,note:e.target.value}))}/></label><button className="btn btn-primary w-full mt-4" disabled={movement.isPending}>{movement.isPending?'Сохраняем…':'Сохранить движение'}</button>{movement.isError&&<p className="text-xs text-red-700">Не удалось сохранить движение.</p>}</form></div></AppShell>;
}

type IntegrationSettingsState = {
  autoSend: boolean;
  syncStock: boolean;
  moyskladTokenConfigured: boolean;
  apiKeyConfigured: boolean;
};
type IntegrationLog = {
  id: number;
  system: string;
  direction: string;
  status: string;
  details: string;
  createdAt: string;
};
const INTEGRATION_API = '/api/omskdelivery/integration';
async function integrationRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${INTEGRATION_API}${path}`, { credentials: 'include', ...init });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? 'Не удалось выполнить операцию.');
  return payload as T;
}

function IntegrationsPage() {
  const [settings, setSettings] = useState<IntegrationSettingsState | null>(null);
  const [logs, setLogs] = useState<IntegrationLog[]>([]);
  const [period, setPeriod] = useState('7d');
  const [selectedProfile, setSelectedProfile] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [apiKey, setApiKey] = useState('');
  const [notice, setNotice] = useState<{ kind: 'success' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState('');
  const [loading, setLoading] = useState(true);
  const apiEndpoint = `${window.location.origin}/api/omskdelivery/integration/1c/orders`;
  const instruction = `Для загрузки заказов из CRM в 1С отправляйте GET-запрос на ${apiEndpoint}\nЗаголовок: X-API-Key: <секретный ключ>\nФормат ответа: JSON, поле orders содержит список заказов.`;

  const refresh = async () => {
    const [nextSettings, nextLogs] = await Promise.all([
      integrationRequest<IntegrationSettingsState>('/settings'),
      integrationRequest<IntegrationLog[]>('/logs'),
    ]);
    setSettings(nextSettings);
    setLogs(nextLogs);
  };
  useEffect(() => {
    refresh().catch((error: Error) => setNotice({ kind: 'error', text: error.message }))
      .finally(() => setLoading(false));
  }, []);

  const downloadFile = async (format: 'xml' | 'csv') => {
    setBusy(format);
    setNotice(null);
    try {
      const query = new URLSearchParams({ period });
      if (selectedProfile) query.set('profile', selectedProfile);
      const response = await fetch(`${INTEGRATION_API}/1c/orders.${format}?${query}`, { credentials: 'include' });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? 'Не удалось сформировать файл.');
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = format === 'xml' ? 'omskdelivery-orders.xml' : 'omskdelivery-register.csv';
      link.click();
      URL.revokeObjectURL(url);
      await refresh();
      setNotice({ kind: 'success', text: 'Файл сформирован и загружен.' });
    } catch (error) {
      setNotice({ kind: 'error', text: (error as Error).message });
    } finally {
      setBusy('');
    }
  };

  const saveSettings = async (patch: Partial<Pick<IntegrationSettingsState, 'autoSend' | 'syncStock'>>) => {
    if (!settings) return;
    const next = { ...settings, ...patch };
    setSettings(next);
    try {
      const saved = await integrationRequest<IntegrationSettingsState>('/settings', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ autoSend: next.autoSend, syncStock: next.syncStock }),
      });
      setSettings(saved);
      setNotice({ kind: 'success', text: 'Настройки сохранены.' });
    } catch (error) {
      setSettings(settings);
      setNotice({ kind: 'error', text: (error as Error).message });
    }
  };

  const importFile = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedFile) return;
    setBusy('import');
    setNotice(null);
    const form = new FormData();
    form.append('file', selectedFile);
    try {
      const result = await integrationRequest<{ added: number; updated: number; total: number }>('/catalog/import', { method: 'POST', body: form });
      setNotice({ kind: 'success', text: `Импорт завершён: добавлено ${result.added}, обновлено ${result.updated} позиций.` });
      setSelectedFile(null);
      await refresh();
    } catch (error) {
      setNotice({ kind: 'error', text: (error as Error).message });
    } finally {
      setBusy('');
    }
  };

  const syncMoysklad = async () => {
    setBusy('sync');
    setNotice(null);
    try {
      const result = await integrationRequest<{ status: string; message: string }>('/moysklad/sync', { method: 'POST' });
      setNotice({ kind: 'success', text: result.message });
      await refresh();
    } catch (error) {
      setNotice({ kind: 'error', text: (error as Error).message });
      await refresh().catch(() => undefined);
    } finally {
      setBusy('');
    }
  };

  const generateKey = async () => {
    setBusy('key');
    setNotice(null);
    try {
      const result = await integrationRequest<{ apiKey: string }>('/1c/api-key', { method: 'POST' });
      setApiKey(result.apiKey);
      await refresh();
      setNotice({ kind: 'success', text: 'Новый ключ создан. Скопируйте его сейчас: повторно показать ключ нельзя.' });
    } catch (error) {
      setNotice({ kind: 'error', text: (error as Error).message });
    } finally {
      setBusy('');
    }
  };

  if (loading) return <AppShell><SkeletonRows/></AppShell>;
  return <AppShell title="Интеграции с учётом"><PageTitle kicker="Учёт и обмен данными" title="1С и Склад" detail="CommerceML, реестры для бухгалтерии и обмен с МойСклад."/>
    {notice && <div role="status" className={`mb-5 rounded-xl p-4 text-sm ${notice.kind === 'error' ? 'bg-[#f8e4df] text-[#983e35]' : 'bg-[#e3eee7] text-[#28665c]'}`}>{notice.text}</div>}
    <div className="grid xl:grid-cols-2 gap-5">
      <section className="card p-5 md:p-6">
        <div className="flex items-start gap-3"><div className="integration-icon"><FileText size={19}/></div><div><h2 className="m-0 text-base font-bold">Обмен с 1С:Предприятие</h2><p className="mt-1 mb-0 text-xs text-[#77847d]">Файлы выгрузки за выбранный период и направление.</p></div></div>
        <div className="grid sm:grid-cols-2 gap-3 mt-5">
          <label><span className="label">Период</span><select className={fieldClass} value={period} onChange={e=>setPeriod(e.target.value)}><option value="today">За сегодня</option><option value="7d">За 7 дней</option><option value="30d">За 30 дней</option></select></label>
          <label><span className="label">Профиль доставки</span><select className={fieldClass} value={selectedProfile} onChange={e=>setSelectedProfile(e.target.value)}><option value="">Все профили</option>{Object.entries(SERVICE_PROFILES).map(([id,item])=><option value={id} key={id}>{item.shortTitle}</option>)}</select></label>
        </div>
        <div className="flex flex-wrap gap-2 mt-4"><button className="btn btn-primary" disabled={!!busy} onClick={()=>downloadFile('xml')}><Download size={15}/>{busy==='xml'?'Формируем…':'Выгрузить заказы в XML'}</button><button className="btn btn-outline" disabled={!!busy} onClick={()=>downloadFile('csv')}><Download size={15}/>{busy==='csv'?'Формируем…':'Реестр для Excel (CSV)'}</button></div>
        <form onSubmit={importFile} className="border-t border-[#e9e6dd] mt-5 pt-5">
          <div className="text-sm font-bold">Импорт товаров, остатков и цен</div><p className="text-xs text-[#77847d] mt-1">CSV или XML до 5 МБ. CSV: артикул, наименование, цена, остаток, единица.</p>
          <div className="flex flex-col sm:flex-row gap-2 mt-3"><input className={`${fieldClass} text-xs`} type="file" accept=".csv,.xml,text/csv,application/xml,text/xml" onChange={e=>setSelectedFile(e.target.files?.[0]??null)}/><button className="btn btn-soft shrink-0" disabled={!selectedFile||!!busy}><Upload size={15}/>{busy==='import'?'Импортируем…':'Импортировать'}</button></div>
        </form>
      </section>

      <section className="card p-5 md:p-6">
        <div className="flex items-start gap-3"><div className="integration-icon"><Cloud size={19}/></div><div><h2 className="m-0 text-base font-bold">МойСклад · REST API</h2><p className="mt-1 mb-0 text-xs text-[#77847d]">{settings?.moyskladTokenConfigured?'Токен настроен на сервере.':'MOYSKLAD_TOKEN не задан: доступен демонстрационный режим.'}</p></div></div>
        <div className="mt-5 space-y-3">
          <label className="integration-toggle"><span><b>Передавать новые заказы автоматически</b><small>Сохраняет настройку интеграции</small></span><input type="checkbox" checked={settings?.autoSend??false} onChange={e=>saveSettings({autoSend:e.target.checked})}/></label>
          <label className="integration-toggle"><span><b>Синхронизировать остатки и оборотную тару</b><small>Сохраняет настройку синхронизации склада</small></span><input type="checkbox" checked={settings?.syncStock??false} onChange={e=>saveSettings({syncStock:e.target.checked})}/></label>
        </div>
        <button className="btn btn-primary mt-5" disabled={!!busy} onClick={syncMoysklad}><RefreshCw size={15}/>{busy==='sync'?'Синхронизируем…':'Запустить синхронизацию сейчас'}</button>
        <p className="text-[11px] text-[#77847d] mt-3 mb-0">Секретный токен не показывается и не хранится в настройках сайта; добавьте его в переменные окружения сервера.</p>
      </section>

      <section className="card p-5 md:p-6">
        <div className="flex items-start gap-3"><div className="integration-icon"><KeyRound size={19}/></div><div><h2 className="m-0 text-base font-bold">Шлюз для 1С-программиста</h2><p className="mt-1 mb-0 text-xs text-[#77847d]">Защищённый JSON API для выгрузки заказов.</p></div></div>
        <div className="mt-4 rounded-xl bg-[#f0f2eb] dark:bg-[#0b1220] p-3"><div className="text-[10px] text-[#75817d] mb-1">GET endpoint</div><code className="text-xs break-all">{apiEndpoint}</code></div>
        <div className="flex flex-wrap gap-2 mt-3"><button className="btn btn-primary" onClick={generateKey} disabled={!!busy}><KeyRound size={15}/>{busy==='key'?'Создаём…':'Сгенерировать новый ключ'}</button><button className="btn btn-outline" onClick={()=>navigator.clipboard.writeText(instruction).then(()=>setNotice({kind:'success',text:'Инструкция скопирована.'})).catch(()=>setNotice({kind:'error',text:'Не удалось скопировать. Выделите текст и скопируйте вручную.'}))}><Copy size={15}/>Скопировать инструкцию</button></div>
        {apiKey && <div className="mt-3 rounded-xl border border-[#d8d5ca] p-3"><b className="text-xs text-[#a34b38]">Показывается только сейчас. Сохраните ключ безопасно.</b><code className="block break-all mt-2 text-xs select-all">{apiKey}</code></div>}
        <pre className="whitespace-pre-wrap text-[10px] leading-relaxed text-[#6d7975] mt-3 mb-0">{instruction}</pre>
      </section>

      <section className="card p-5 md:p-6">
        <div className="flex items-start gap-3"><div className="integration-icon"><History size={19}/></div><div><h2 className="m-0 text-base font-bold">Журнал обмена</h2><p className="mt-1 mb-0 text-xs text-[#77847d]">Последние действия интеграций.</p></div></div>
        {logs.length ? <div className="overflow-x-auto mt-4"><table className="w-full min-w-[610px] text-left"><thead className="text-[10px] uppercase tracking-wider text-[#77837c]"><tr>{['Дата и время','Система','Направление','Статус','Детали'].map(label=><th className="px-3 py-3" key={label}>{label}</th>)}</tr></thead><tbody>{logs.map(log=><tr key={log.id} className="border-t border-[#e9e6dd] text-[11px]"><td className="px-3 py-3 whitespace-nowrap">{new Date(log.createdAt).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})}</td><td className="px-3 py-3 whitespace-nowrap">{log.system}</td><td className="px-3 py-3">{log.direction}</td><td className="px-3 py-3"><span className={`status ${log.status==='Ошибка'?'status-alert':log.status==='Демо-режим'?'status-new':'status-done'}`}>{log.status}</span></td><td className="px-3 py-3 min-w-[190px]">{log.details}</td></tr>)}</tbody></table></div> : <div className="mt-4 text-sm text-[#77847d]">Операций пока нет. Экспорт, импорт или синхронизация появятся в журнале.</div>}
        <button className="btn btn-outline mt-3" onClick={()=>refresh().catch((error:Error)=>setNotice({kind:'error',text:error.message}))}><RefreshCw size={14}/>Обновить журнал</button>
      </section>
    </div>
  </AppShell>;
}

function RetentionPage() {
 const q=useGetDeliveryRetention();const orders=useGetDeliveryOrders(undefined,{query:{queryKey:getGetDeliveryOrdersQueryKey()}});const repeat=useRepeatDeliveryOrder();const [filter,setFilter]=useState('');const filtered=q.data?.filter(x=>!filter||`${x.customerName} ${x.phone}`.toLowerCase().includes(filter.toLowerCase()))??[];
 if(q.isLoading)return <AppShell><SkeletonRows/></AppShell>;if(q.isError)return <AppShell><LoadError retry={()=>q.refetch()}/></AppShell>;
 return <AppShell title="Повторные доставки"><PageTitle kicker="Забота о постоянных клиентах" title="Пора повторить" detail="Клиенты, которым скоро может понадобиться новая доставка."/>
 <div className="card p-4 mb-4 relative"><Search size={16} className="absolute left-7 top-7 text-[#89958e]"/><input className={`${fieldClass} pl-10`} value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Найти клиента или телефон"/></div>
 <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">{filtered.map(x=>{const prev=orders.data?.find(o=>o.orderNumber===x.lastOrderNumber);return <article key={x.customerId} className="card p-5"><div className="flex justify-between gap-2"><div className="w-10 h-10 rounded-full bg-[#e7ede4] text-[#42685e] grid place-items-center font-bold">{x.customerName.slice(0,1)}</div><span className={`status ${x.daysSinceOrder>30?'status-new':'status-neutral'}`}>{x.daysSinceOrder} дн. без заказа</span></div><h2 className="display text-xl font-extrabold mt-4 mb-1">{x.customerName}</h2><a className="text-xs text-[#4a7368] no-underline" href={`tel:${x.phone}`}>{x.phone}</a><div className="grid grid-cols-2 gap-2 mt-4"><Fact label="Обычно заказывает" value={cargoText[x.cargoType]}/><Fact label="Тара к возврату" value={`${x.outstandingContainers} шт.`}/></div><div className="mt-4 flex justify-between text-[10px] text-[#77847d]"><span>Последний заказ {x.lastOrderNumber}</span><span>{new Date(x.suggestedNextDate).toLocaleDateString('ru-RU',{day:'numeric',month:'short'})}</span></div><button className="btn btn-primary w-full mt-4" disabled={repeat.isPending||!prev} onClick={()=>prev&&repeat.mutate({orderId:prev.id},{onSuccess:()=>{q.refetch();queryClient.invalidateQueries({queryKey:getGetDeliveryOrdersQueryKey()});queryClient.invalidateQueries({queryKey:getGetDeliveryDashboardQueryKey()});}})}><RefreshCw size={14}/> {prev?'Создать повторный заказ':'Последний заказ недоступен'}</button></article>})}{!filtered.length&&<div className="card md:col-span-2 xl:col-span-3"><Empty text="Пока нет клиентов для повторного контакта"/></div>}</div></AppShell>;
}

function TrackingPage() {
 const p=useParams<{trackingNumber:string}>();const number=p.trackingNumber??'';const q=useGetDeliveryPublicTracking(number,{query:{enabled:!!number,queryKey:getGetDeliveryPublicTrackingQueryKey(number)}});const proof=useGetDeliveryPublicProof(number,{query:{enabled:!!number,queryKey:getGetDeliveryPublicProofQueryKey(number)}});
 const [input,setInput]=useState(number);const [,setLocation]=useLocation();
 const proofUrl=useMemo(()=>proof.data?URL.createObjectURL(proof.data):null,[proof.data]);
 useEffect(()=>()=>{if(proofUrl)URL.revokeObjectURL(proofUrl)},[proofUrl]);
  if(number&&q.isLoading)return <div className="min-h-[100dvh] grid place-items-center"><div className="card w-[min(90vw,540px)] p-7"><div className="skeleton w-36 mb-4"/><SkeletonRows/></div></div>;
 return <div className="min-h-[100dvh] bg-[#f3f2ea] px-4 py-6 md:py-12"><div className="max-w-2xl mx-auto"><Link href="/" className="flex items-center gap-3 text-[#294743] no-underline mb-8"><span className="brand-mark">55</span><b className="display">ОмскДоставка · отслеживание</b></Link>
 <form className="card p-4 flex gap-2 mb-5" onSubmit={e=>{e.preventDefault();setLocation(`/track/${input.trim()}`)}}><input className={fieldClass} value={input} onChange={e=>setInput(e.target.value)} placeholder="Введите номер отслеживания"/><button className="btn btn-primary">Найти</button></form>
  {!number?<div className="card p-8 text-center"><div className="w-12 h-12 rounded-full bg-[#e5eee6] text-[#4b766a] grid place-items-center mx-auto"><Search size={20}/></div><h1 className="display text-2xl font-extrabold">Введите номер отслеживания</h1><p className="text-sm text-[#77837d]">Он указан в подтверждении заказа.</p></div>:q.isError||!q.data?<div className="card p-8 text-center"><div className="w-12 h-12 rounded-full bg-[#f5e8d7] text-[#986642] grid place-items-center mx-auto"><Search size={20}/></div><h1 className="display text-2xl font-extrabold">Заказ не найден</h1><p className="text-sm text-[#77837d]">Проверьте номер отслеживания в сообщении о заказе.</p></div>:<><section className="card p-6 md:p-8"><div className="flex justify-between gap-3"><div><div className="text-[10px] uppercase tracking-[.16em] font-bold text-[#75827c]">Заказ {q.data.orderNumber}</div><h1 className="display text-3xl font-extrabold mt-2">{q.data.statusLabel}</h1></div><span className={`status ${statusClass(q.data.status)}`}>{statusText[q.data.status]}</span></div><div className="grid sm:grid-cols-2 gap-3 mt-6"><Fact label="Адрес" value={`${q.data.maskedAddress}, ${q.data.district}`}/><Fact label="Окно доставки" value={q.data.timeWindow}/><Fact label="Курьер" value={q.data.courierName??'Будет назначен'}/><Fact label="Телефон курьера" value={q.data.courierPhone??'—'}/></div>{q.data.courierPhone&&<a href={`tel:${q.data.courierPhone}`} className="btn btn-soft mt-4"><Phone size={14}/> Позвонить курьеру</a>}<div className="border-t border-[#e9e6dd] mt-7 pt-6"><b className="text-sm">Путь заказа</b><div className="mt-4 space-y-4">{q.data.timeline.map((t,i)=><div key={`${t.timestamp}-${i}`} className="flex gap-3"><span className={`w-7 h-7 shrink-0 rounded-full grid place-items-center ${i===0?'bg-[#dcece3] text-[#367064]':'bg-[#eff0e9] text-[#76857d]'}`}><Check size={13}/></span><div className="flex-1"><div className="flex justify-between gap-3"><b className="text-xs">{t.label}</b><time className="mono text-[10px] text-[#87928b]">{new Date(t.timestamp).toLocaleString('ru-RU',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})}</time></div>{t.note&&<p className="text-xs text-[#7a867f] mt-1">{t.note}</p>}</div></div>)}</div></div></section>
 {(q.data.proofUrl||proofUrl)&&<section className="card p-5 mt-5"><b className="text-sm">Фото вручения</b><img className="mt-3 rounded-xl w-full max-h-[390px] object-cover" src={q.data.proofUrl??proofUrl??''} alt="Подтверждение вручения заказа"/></section>}</>}
 <div className="text-center text-[10px] text-[#849088] mt-6">ОмскДоставка 55 · поддержка ежедневно 08:00–22:00</div></div></div>;
}

function LoginRedirect() {
 const session=useGetDeliverySession();const [,setLocation]=useLocation();
  useEffect(()=>{if(session.data?.authenticated)setLocation(session.data.user?.role==='courier'?'/courier':'/dashboard')},[session.data?.authenticated,session.data?.user?.role,setLocation]);
 if(session.isLoading)return <div className="min-h-[100dvh] grid place-items-center"><div className="skeleton w-48"/></div>;
  if(session.data?.authenticated)return null;
 return <LoginPage/>;
}

function ProtectedPage({children,roles}:{children:ReactNode;roles:('owner'|'dispatcher'|'courier')[]}) {
  const session=useGetDeliverySession();const [,setLocation]=useLocation();
  useEffect(()=>{if(!session.isLoading&&!session.data?.authenticated)setLocation('/login')},[session.isLoading,session.data?.authenticated,setLocation]);
  if(session.isLoading)return <div className="min-h-[100dvh] grid place-items-center"><div className="skeleton w-48"/></div>;
  if(!session.data?.authenticated)return null;
  if(!session.data.user?.role||!roles.includes(session.data.user.role))return <AppShell title="Недостаточно прав"><div className="card p-8 text-center"><ShieldCheck size={28} className="mx-auto text-[#688277]"/><h1 className="display text-2xl font-extrabold mt-3">Нет доступа к разделу</h1><p className="text-sm text-[#77837d]">Обратитесь к владельцу смены, если вам нужна эта страница.</p></div></AppShell>;
  return <>{children}</>;
}

function Router() {
 const [location] = useLocation();
 return <ErrorBoundary resetKey={location}><Switch>
   <Route path="/" component={PublicPage}/><Route path="/login" component={LoginRedirect}/><Route path="/dashboard" component={()=><ProtectedPage roles={['owner','dispatcher']}><DashboardPage/></ProtectedPage>}/>
   <Route path="/dispatch" component={()=><ProtectedPage roles={['owner','dispatcher']}><DispatchPage/></ProtectedPage>}/><Route path="/orders" component={()=><ProtectedPage roles={['owner','dispatcher','courier']}><OrdersPage/></ProtectedPage>}/><Route path="/orders/:id" component={()=><ProtectedPage roles={['owner','dispatcher','courier']}><OrderDetailPage/></ProtectedPage>}/>
   <Route path="/courier" component={()=><ProtectedPage roles={['courier']}><CourierPage/></ProtectedPage>}/><Route path="/finance" component={()=><ProtectedPage roles={['owner']}><FinancePage/></ProtectedPage>}/><Route path="/containers" component={()=><ProtectedPage roles={['owner','dispatcher']}><ContainersPage/></ProtectedPage>}/>
   <Route path="/retention" component={()=><ProtectedPage roles={['owner','dispatcher']}><RetentionPage/></ProtectedPage>}/><Route path="/integrations" component={()=><ProtectedPage roles={['owner']}><IntegrationsPage/></ProtectedPage>}/><Route path="/track" component={TrackingPage}/><Route path="/track/:trackingNumber" component={TrackingPage}/><Route component={NotFound}/>
 </Switch></ErrorBoundary>;
}

function AppRoutes() {
  useGetDeliveryHealth({query:{queryKey:getGetDeliveryHealthQueryKey(),refetchInterval:60_000}});
  return <TooltipProvider><WouterRouter base={import.meta.env.BASE_URL.replace(/\/$/,'')}><Suspense fallback={<div className="min-h-[50vh] grid place-items-center text-sm text-[#71807a]">Загружаем карту…</div>}><Router/></Suspense></WouterRouter><Toaster/></TooltipProvider>;
}
function App() { return <QueryClientProvider client={queryClient}><ThemeProvider><ServiceProfileProvider><AppRoutes/></ServiceProfileProvider></ThemeProvider></QueryClientProvider>; }
export default App;
