import type { components } from "./schema";

/** Response and request bodies, generated from the API's OpenAPI schema (npm run api:generate). */
export type Schemas = components["schemas"];

export type Gig = Schemas["GigResponse"];
export type GigListItem = Schemas["GigListItem"];
export type GigPackage = Schemas["GigPackageResponse"];
export type Category = Schemas["CategoryResponse"];
export type Order = Schemas["OrderResponse"];
export type OrderListItem = Schemas["OrderListItem"];
export type OrderStatus = Schemas["OrderStatus"];
export type EscrowStatus = Schemas["EscrowStatus"];
export type GigStatus = Schemas["GigStatus"];
export type User = Schemas["UserWithProfile"];
export type UserRole = Schemas["UserRole"];
export type Notification = Schemas["NotificationResponse"];
export type Message = Schemas["MessageResponse"];
export type Review = Schemas["ReviewListItem"];
export type Token = Schemas["Token"];
