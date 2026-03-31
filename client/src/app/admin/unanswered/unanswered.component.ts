import { Component, OnInit } from '@angular/core';
import { environment } from '../../../environments/environment';

@Component({
    standalone: false,
    selector: 'app-unanswered',
    templateUrl: './unanswered.component.html',
    styleUrls: ['./unanswered.component.scss']
})
export class UnansweredQuestionsComponent implements OnInit {
    questions: any[] = [];
    loading: boolean = true;
    filter: 'all' | 'missing' | 'resolved' = 'missing';
    apiUrl = `${environment.apiUrl}/admin`;

    constructor() { }

    ngOnInit() {
        this.loadQuestions();
    }

    get filteredQuestions() {
        if (this.filter === 'all') return this.questions;
        if (this.filter === 'missing') return this.questions.filter(q => !q.is_resolved);
        return this.questions.filter(q => q.is_resolved);
    }

    async loadQuestions() {
        this.loading = true;
        try {
            const response = await fetch(`${this.apiUrl}/unanswered`);
            if (!response.ok) throw new Error('Lỗi tải dữ liệu');
            this.questions = await response.json();
        } catch (err) {
            console.error(err);
        } finally {
            this.loading = false;
        }
    }

    async resolveQuestion(q: any) {
        try {
            const response = await fetch(`${this.apiUrl}/unanswered/${q.id}/resolve`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ answer: q.input_answer })
            });
            if (response.ok) {
                q.is_resolved = true;
                q.manual_answer = q.input_answer;
                alert('Đã cập nhật câu trả lời!');
            }
        } catch (err) {
            alert('Lỗi khi gửi phản hồi');
        }
    }

    async deleteQuestion(id: number) {
        if (!confirm('Xoá câu hỏi này?')) return;
        try {
            const response = await fetch(`${this.apiUrl}/unanswered/${id}`, {
                method: 'DELETE'
            });
            if (response.ok) {
                this.questions = this.questions.filter(q => q.id !== id);
            }
        } catch (err) {
            alert('Lỗi khi xoá');
        }
    }
}
