import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
import { HomeComponent } from './home/home.component';
import { ChatComponent } from './chat/chat.component';
import { AdminComponent } from './admin/admin.component';
import { DashboardComponent } from './admin/dashboard/dashboard.component';
import { DataUploadComponent } from './admin/data-upload/data-upload.component';
import { SearchComponent } from './admin/search/search.component';
import { DocumentsComponent } from './admin/documents/documents.component';
import { UnansweredQuestionsComponent } from './admin/unanswered/unanswered.component';
import { FeedbackComponent } from './admin/feedback/feedback.component';
import { AdminLoginComponent } from './admin/login/login.component';
import { ForbiddenComponent } from './admin/forbidden/forbidden.component';
import { AdminGuard } from './guards/admin.guard';
import { DocumentDetailComponent } from './admin/document-detail/document-detail.component';

const routes: Routes = [
  { path: '', component: HomeComponent },
  { path: 'chat', component: ChatComponent },
  { path: 'login', component: AdminLoginComponent },
  { path: 'admin/login', redirectTo: 'login', pathMatch: 'full' },
  { path: '403', component: ForbiddenComponent },
  {
    path: 'admin',
    component: AdminComponent,
    canActivate: [AdminGuard],
    children: [
      { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
      { path: 'dashboard', component: DashboardComponent },
      { path: 'feedback', component: FeedbackComponent },
      { path: 'documents', component: DocumentsComponent },
      { path: 'documents/:fileId', component: DocumentDetailComponent },
      { path: 'unanswered', component: UnansweredQuestionsComponent },
      { path: 'data-upload', component: DataUploadComponent },
      { path: 'search', component: SearchComponent }
    ]
  }
];

@NgModule({
  imports: [RouterModule.forRoot(routes)],
  exports: [RouterModule]
})
export class AppRoutingModule { }
