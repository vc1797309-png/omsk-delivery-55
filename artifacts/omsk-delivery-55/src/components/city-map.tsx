import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip } from 'react-leaflet';
import { Link } from 'wouter';
import 'leaflet/dist/leaflet.css';

type MapOrder = {
  id: number;
  orderNumber: string;
  address: string;
  district: string;
  status: string;
  driverId: number | null;
  latitude: number;
  longitude: number;
};

type MapDriver = {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  stopCount: number;
};

type CityMapProps = {
  center: [number, number];
  orders: MapOrder[];
  drivers: MapDriver[];
  selectedOrderId?: number;
  onSelect?: (id: number) => void;
};

export default function CityMap({
  center,
  orders,
  drivers,
  selectedOrderId,
  onSelect,
}: CityMapProps) {
  return (
    <MapContainer
      center={center}
      zoom={12}
      minZoom={10}
      maxZoom={17}
      scrollWheelZoom
      className="osm-map"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {orders.map((order, index) => {
        const unassigned =
          !order.driverId && !['delivered', 'cancelled'].includes(order.status);
        const color =
          order.id === selectedOrderId
            ? '#e59d60'
            : unassigned
              ? '#b76848'
              : order.status === 'delivered'
                ? '#739183'
                : '#28756b';

        return (
          <CircleMarker
            key={order.id}
            center={[order.latitude, order.longitude]}
            radius={order.id === selectedOrderId ? 9 : 7}
            pathOptions={{
              color: '#fff',
              weight: 2,
              fillColor: color,
              fillOpacity: 0.96,
            }}
            eventHandlers={{ click: () => onSelect?.(order.id) }}
          >
            <Tooltip permanent direction="top" offset={[0, -7]}>
              {index + 1}
            </Tooltip>
            <Popup>
              <b>{order.orderNumber}</b>
              <br />
              {order.address}
              <br />
              {order.district}
              <br />
              <Link href={`/orders/${order.id}`}>Открыть заказ</Link>
            </Popup>
          </CircleMarker>
        );
      })}
      {drivers.map((driver) => (
        <CircleMarker
          key={`driver-${driver.id}`}
          center={[driver.latitude, driver.longitude]}
          radius={9}
          pathOptions={{
            color: '#f8f6ef',
            weight: 3,
            fillColor: '#253e45',
            fillOpacity: 1,
          }}
        >
          <Tooltip direction="bottom">
            {driver.name.split(' ')[0]} · {driver.stopCount} точек
          </Tooltip>
          <Popup>
            <b>{driver.name}</b>
            <br />
            Курьер · {driver.stopCount} точек
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
