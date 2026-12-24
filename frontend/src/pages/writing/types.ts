export interface StepProps {
  noticeId: string;
  scope: string;
  person: string;
  onError: (reason: unknown) => void;
}
