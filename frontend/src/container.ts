/**
 * Composition root: the one place that builds the concrete classes and connects them. It is the only file
 * allowed to import from a feature's data/ folder (the architecture test checks this). Screens get services
 * from here through providers and hooks, never by building them.
 *
 * A feature adds itself by building its repository and service below and adding the service to Container.
 */
import { apiBaseUrl, createHttpClient } from '@/shared/api/httpClient';
import { ACCESS_TOKEN_KEY, REFRESH_TOKEN_KEY, SESSION_KEY, secureValue } from '@/shared/storage/tokenStore';

import { AssistantService } from './features/assistant/application/assistantService';
import { ApiAssistantRepository } from './features/assistant/data/apiAssistantRepository';
import { AuthService } from './features/auth/application/authService';
import { BudgetsService } from './features/budgets/application/budgetsService';
import { CategoriesService } from './features/categories/application/categoriesService';
import { ApiCategoriesRepository } from './features/categories/data/apiCategoriesRepository';
import { ApiBudgetsRepository } from './features/budgets/data/apiBudgetsRepository';
import { ApiAuthRepository } from './features/auth/data/apiAuthRepository';
import { entraConfig } from './features/auth/data/entraConfig';
import { EntraIdentityProvider } from './features/auth/data/entraIdentityProvider';
import { SecureTokenStore } from './features/auth/data/secureTokenStore';
import { HomeService } from './features/home/application/homeService';
import { MemoriesService } from './features/memories/application/memoriesService';
import { ApiMemoriesRepository } from './features/memories/data/apiMemoriesRepository';
import { ReceiptsService } from './features/receipts/application/receiptsService';
import { ApiReceiptsRepository } from './features/receipts/data/apiReceiptsRepository';
import { ScanService } from './features/scan/application/scanService';
import { ApiScanUploader } from './features/scan/data/apiScanUploader';
import { ApiHomeRepository } from './features/home/data/apiHomeRepository';
import { NotificationsService } from './features/notifications/application/notificationsService';
import { ApiNotificationsRepository } from './features/notifications/data/apiNotificationsRepository';
import { TrendsService } from './features/trends/application/trendsService';
import { ApiTrendsRepository } from './features/trends/data/apiTrendsRepository';
import { SubscriptionsService } from './features/subscriptions/application/subscriptionsService';
import { ApiSubscriptionsRepository } from './features/subscriptions/data/apiSubscriptionsRepository';
import { ExpoReminders } from './features/subscriptions/data/expoReminders';

/** The services screens may use. Repositories and the HTTP client stay inside this file. */
export type Container = {
  auth: AuthService;
  home: HomeService;
  budgets: BudgetsService;
  categories: CategoriesService;
  assistant: AssistantService;
  memories: MemoriesService;
  receipts: ReceiptsService;
  scan: ScanService;
  subscriptions: SubscriptionsService;
  notifications: NotificationsService;
  trends: TrendsService;
};

export function createContainer(): Container {
  // The client asks the auth service for the token on each request, and tells it when the token is
  // rejected. `auth` is assigned before any request can run.
  let auth: AuthService | null = null;
  const http = createHttpClient({
    baseUrl: apiBaseUrl,
    getToken: () => auth?.tokenForRequest() ?? null,
    onUnauthorized: (token, retried) => auth?.handleUnauthorized(token, retried) ?? null,
  });

  auth = new AuthService(
    new EntraIdentityProvider(entraConfig),
    new ApiAuthRepository(http),
    new SecureTokenStore({
      session: secureValue(SESSION_KEY),
      accessToken: secureValue(ACCESS_TOKEN_KEY),
      refreshToken: secureValue(REFRESH_TOKEN_KEY),
    }),
  );

  const home = new HomeService(new ApiHomeRepository(http));

  const budgets = new BudgetsService(new ApiBudgetsRepository(http));

  const categories = new CategoriesService(new ApiCategoriesRepository(http));

  const assistant = new AssistantService(new ApiAssistantRepository(http));

  // What the Standard assistant remembers (D082), for the Memories page in Settings.
  const memories = new MemoriesService(new ApiMemoriesRepository(http));

  const receiptsRepository = new ApiReceiptsRepository(http);
  const receipts = new ReceiptsService(receiptsRepository);

  // Scan sends photos with its own uploader and reads, saves and checks receipts like the Receipts feature.
  const uploader = new ApiScanUploader(http);
  const scan = new ScanService({
    upload: (photo) => uploader.upload(photo),
    remove: (id) => uploader.remove(id),
    receipt: (id) => receiptsRepository.receipt(id),
    receipts: () => receiptsRepository.receipts(),
    categories: () => receiptsRepository.categories(),
    confirm: (id, payload) => receiptsRepository.confirm(id, payload),
    createManual: (payload, requestKey) => receiptsRepository.createManual(payload, requestKey),
    createPaidSubscription: (payload, requestKey) => receiptsRepository.createPaidSubscription(payload, requestKey),
    budgets: (month) => receiptsRepository.budgets(month),
    monthTotal: (month) => receiptsRepository.monthTotal(month),
    photo: (id) => receiptsRepository.photo(id),
  });

  // Subscriptions (D065): the API, and the phone's own notifications for the reminders.
  const subscriptions = new SubscriptionsService(new ApiSubscriptionsRepository(http), new ExpoReminders());

  const notifications = new NotificationsService(new ApiNotificationsRepository(http));

  const trends = new TrendsService(new ApiTrendsRepository(http));

  return { auth, home, budgets, categories, assistant, memories, receipts, scan, subscriptions, notifications, trends };
}

let instance: Container | null = null;

/** The app's container, built on first use. */
export function getContainer(): Container {
  instance ??= createContainer();
  return instance;
}
