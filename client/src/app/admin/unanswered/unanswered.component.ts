import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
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

    constructor(private cdr: ChangeDetectorRef) { }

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
            const response = await fetch(`${this.apiUrl}/unanswered`, { credentials: 'include' });
            if (!response.ok) throw new Error('Lỗi tải dữ liệu');
            const data = await response.json();
            // Khởi tạo input_answer rỗng cho từng câu hỏi
            this.questions = data.map((q: any) => ({ ...q, input_answer: '' }));
        } catch (err) {
            console.error(err);
        } finally {
            this.loading = false;
            this.cdr.detectChanges();
        }
    }

    async resolveQuestion(q: any) {
        if (!q.input_answer?.trim()) return;

        try {
            const response = await fetch(`${this.apiUrl}/unanswered/${q.id}/resolve`, {
                method: 'POST',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ answer: q.input_answer })
            });
            if (response.ok) {
                q.is_resolved = true;
                q.manual_answer = q.input_answer;
                q.input_answer = ''; // Xoá nội dung sau khi gửi thành công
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
                method: 'DELETE',
                credentials: 'include'
            });
            if (response.ok) {
                this.questions = this.questions.filter(q => q.id !== id);
            }
        } catch (err) {
            alert('Lỗi khi xoá');
        }
    }
}
