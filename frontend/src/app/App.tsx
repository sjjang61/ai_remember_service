import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Spinner } from "@/components/ui/feedback";
import { Providers } from "./providers";
import { Layout, RequireAuth } from "./Layout";
import { SpaceLayout } from "./SpaceLayout";
import { LandingPage } from "@/pages/LandingPage";
import { LoginPage, SignupPage } from "@/pages/AuthPages";
import { SpacesPage } from "@/pages/SpacesPage";
import { SpaceNewPage } from "@/pages/SpaceNewPage";
import { UploadPage } from "@/pages/UploadPage";
import { ParticipantsPage } from "@/pages/ParticipantsPage";
import { PersonaPage } from "@/pages/PersonaPage";
import { TimelinePage } from "@/pages/TimelinePage";
import { EventDetailPage } from "@/pages/EventDetailPage";
import { ChatPage, ChatStartPage } from "@/pages/ChatPage";
import { ChatHistoryPage } from "@/pages/ChatHistoryPage";
import { FarewellPage } from "@/pages/FarewellPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { SpaceHomePage } from "@/pages/SpaceHomePage";
import { PhotosPage } from "@/pages/PhotosPage";
import { MorePage } from "@/pages/MorePage";

// Leaflet은 지도 화면에서만 로드
const MapPage = lazy(() => import("@/pages/MapPage").then((m) => ({ default: m.MapPage })));

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route element={<RequireAuth />}>
          <Route path="/spaces" element={<SpacesPage />} />
          <Route path="/spaces/new" element={<SpaceNewPage />} />
          <Route path="/spaces/:id" element={<SpaceLayout />}>
            <Route index element={<SpaceHomePage />} />
            <Route path="photos" element={<PhotosPage />} />
            <Route path="more" element={<MorePage />} />
            <Route path="upload" element={<UploadPage />} />
            <Route path="participants" element={<ParticipantsPage />} />
            <Route path="persona" element={<PersonaPage />} />
            <Route path="memories" element={<TimelinePage />} />
            <Route path="memories/:eventId" element={<EventDetailPage />} />
            <Route
              path="map"
              element={
                <Suspense fallback={<Spinner />}>
                  <MapPage />
                </Suspense>
              }
            />
            <Route path="chats" element={<ChatHistoryPage />} />
            <Route path="chat/new" element={<ChatStartPage />} />
            <Route path="chat/:sessionId" element={<ChatPage />} />
            <Route path="farewell" element={<FarewellPage />} />
          </Route>
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <Providers>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </Providers>
  );
}
