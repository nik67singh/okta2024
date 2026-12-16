import { Chat } from '../../_components/Chat';

export default async function Page({
  params,
}: {
  params: Promise<{ thread: string }>;
}) {
  const { thread: threadId } = await params;
  return <Chat key={threadId} threadId={threadId} />;
}
