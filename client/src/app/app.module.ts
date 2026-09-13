import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { FormsModule, ReactiveFormsModule } from '@angular/forms';
import { HttpClientModule } from '@angular/common/http';

import { AppRoutingModule } from './app-routing.module';
import { AppComponent } from './app.component';
import { HomeComponent } from './home/home.component';
import { ChatComponent } from './chat/chat.component';
import { AdminComponent } from './admin/admin.component';
import { DashboardComponent } from './admin/dashboard/dashboard.component';
import { DataUploadComponent } from './admin/data-upload/data-upload.component';
import { SearchComponent } from './admin/search/search.component';
import { ChatbotComponent } from './chatbot/chatbot.component';
import { DocumentsComponent } from './admin/documents/documents.component';
import { UnansweredQuestionsComponent } from './admin/unanswered/unanswered.component';
import { ChatFeedbackComponent } from './chat-feedback/chat-feedback.component';
import { FeedbackComponent } from './admin/feedback/feedback.component';
import { AdminLoginComponent } from './admin/login/login.component';
import { ForbiddenComponent } from './admin/forbidden/forbidden.component';
import { DocumentDetailComponent } from './admin/document-detail/document-detail.component';

@NgModule({
  declarations: [
    AppComponent,
    HomeComponent,
    ChatComponent,
    AdminComponent,
    DashboardComponent,
    FeedbackComponent,
    DataUploadComponent,
    SearchComponent,
    DocumentsComponent,
    UnansweredQuestionsComponent,
    AdminLoginComponent,
    ForbiddenComponent,
    DocumentDetailComponent
  ],
  imports: [
    BrowserModule,
    AppRoutingModule,
    FormsModule,
    ReactiveFormsModule,
    HttpClientModule,
    ChatbotComponent,
    ChatFeedbackComponent
  ],
  providers: [],
  bootstrap: [AppComponent]
})
export class AppModule { }
