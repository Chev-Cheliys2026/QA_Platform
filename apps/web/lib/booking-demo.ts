export const bookingDemoCookie = "qa_uz_booking_demo";
export const bookingDemoCompleted = "completed";

export function rememberBookingDemo() {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${bookingDemoCookie}=${bookingDemoCompleted}; Path=/; Max-Age=86400; SameSite=Lax${secure}`;
}
