// Adaptado de assistant-ui templates/minimal, tag @assistant-ui/react@0.15.30.
// Origen y cambios locales: README.md en este directorio. Licencia MIT.
import { memo, type ComponentType, type PropsWithChildren, type ReactNode } from "react";
import {
  AuiIf,
  groupPartByType,
  AttachmentPrimitive,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
  type TextMessagePartComponent,
  type ReasoningMessagePartComponent,
  type ToolCallMessagePartComponent,
} from "@assistant-ui/react";
import {PendingActivity} from "../../activity_view";
import { VoiceButton } from "../../voice";

type ThreadProps = {
  Text: TextMessagePartComponent;
  Reasoning: ReasoningMessagePartComponent;
  ToolFallback: ToolCallMessagePartComponent;
  ToolGroup: ComponentType<PropsWithChildren<{ indices: readonly number[] }>>;
  permissions: ReactNode;
  notices?: ReactNode;
  attachments: ReactNode;
  addAttachment: ReactNode;
  contextControls?: ReactNode;
  suggestions?: ReactNode;
  // Contenido previo a los mensajes, por ejemplo lo que quedó pendiente antes de recargar.
  leading?: ReactNode;
  welcomeTitle?: string;
  welcomeText?: string;
  inputPlaceholder?: string;
  messageExtras?: (id: string) => ReactNode;
  // Firma de cada respuesta: nombre e ícono del asistente que eligió el host.
  assistantName?: string;
  assistantLogo?: string;
  // Espera entre Enviar y la respuesta, cuando todavía no hay mensaje del asistente.
  pendingResponse?: string;
  composerBlocked?: boolean;
  composerNotice?: ReactNode;
};

export function Thread({
  Text,
  Reasoning,
  ToolFallback,
  ToolGroup,
  permissions,
  notices,
  attachments,
  addAttachment,
  contextControls,
  suggestions,
  messageExtras,
  assistantName,
  assistantLogo,
  pendingResponse,
  composerBlocked,
  composerNotice,
  leading,
  welcomeTitle = "¿En qué te ayudo?",
  welcomeText = "Consulta información o pide una acción.",
  inputPlaceholder = "Escribe tu mensaje…",
}: ThreadProps) {
  const isEmpty = useAuiState((s) => s.thread.messages.length === 0);
  // Permisos y avisos van dentro de la última respuesta: con `turnAnchor="top"` assistant-ui
  // reserva el alto de la pantalla para esa respuesta, y lo que quede afuera aparece debajo del
  // espacio reservado, lejos del texto.
  const lastIsAssistant = useAuiState((s) => s.thread.messages.at(-1)?.role === "assistant");
  const trailing = <>{notices}{permissions}</>;
  return (
    <ThreadPrimitive.Root className="thread">
      <ThreadPrimitive.Viewport className="viewport" turnAnchor="top">
        <div className={`thread-content${isEmpty ? " thread-empty" : ""}`}>
          <ThreadPrimitive.Empty>
            <div className="welcome">
              {assistantLogo && <img className="welcome-logo" src={assistantLogo} alt="" />}
              {welcomeTitle}
              <p>{welcomeText}</p>
              {suggestions}
            </div>
          </ThreadPrimitive.Empty>
          {leading}
          <div data-slot="aui_message-group">
            <ThreadPrimitive.Messages>
              {() => <ThreadMessage Text={Text} Reasoning={Reasoning} ToolFallback={ToolFallback} ToolGroup={ToolGroup} messageExtras={messageExtras} assistantName={assistantName} assistantLogo={assistantLogo} trailing={trailing} />}
            </ThreadPrimitive.Messages>
            {pendingResponse && (
              <div className="message assistant is-running is-pending">
                <MessageAuthor name={assistantName} logo={assistantLogo} />
                <PendingActivity label={pendingResponse} />
              </div>
            )}
          </div>
          {!lastIsAssistant && trailing}
          <ThreadPrimitive.ViewportFooter
            data-slot="aui_thread-viewport-footer"
            className="thread-footer"
          >
            <ThreadPrimitive.ScrollToBottom
              data-bottom
              className="scroll-bottom"
            >
              ↓ Ir al último mensaje
            </ThreadPrimitive.ScrollToBottom>
            {composerNotice}
            {contextControls}
            <Composer composerBlocked={composerBlocked} attachments={attachments} addAttachment={addAttachment} inputPlaceholder={inputPlaceholder} />
          </ThreadPrimitive.ViewportFooter>
        </div>
      </ThreadPrimitive.Viewport>
    </ThreadPrimitive.Root>
  );
}

const ThreadMessage = memo(function ThreadMessage({
  Text,
  Reasoning,
  ToolFallback,
  ToolGroup,
  messageExtras,
  assistantName,
  assistantLogo,
  trailing,
}: Pick<ThreadProps, "Text" | "Reasoning" | "ToolFallback" | "ToolGroup" | "messageExtras" | "assistantName" | "assistantLogo"> & { trailing?: ReactNode }) {
  const role = useAuiState((s) => s.message.role);
  const author = useAuiState((s) => s.message.metadata?.custom?.author) as string | undefined;
  const id = useAuiState((s) => s.message.id);
  const running = useAuiState((s) => s.message.status?.type === "running");
  const isLast = useAuiState((s) => s.message.isLast);
  if (role === "user") return <UserMessage />;
  return (
    <MessagePrimitive.Root
      className={`message assistant${running ? " is-running" : ""}`}
      data-slot="aui_assistant-message-root"
    >
      <MessageAuthor name={author ?? assistantName} logo={assistantLogo} />
      {/* La actividad del turno va en un lugar fijo, con o sin llamadas: así no se vuelve a
          montar al llegar la primera herramienta ni cuando la respuesta se detiene sin llamadas. */}
      <ToolGroup indices={[]} />
      <MessagePrimitive.GroupedParts groupBy={groupPartByType({ "tool-call": ["group-tools"] })}>
        {({ part }) => {
          if (part.type === "group-tools") return null;
          if (part.type === "text") return <Text {...part} />;
          if (part.type === "reasoning") return <Reasoning {...part} />;
          if (part.type === "tool-call")
            return part.toolUI ?? <ToolFallback {...part} />;
          return null;
        }}
      </MessagePrimitive.GroupedParts>
      {messageExtras?.(id)}
      {isLast && <div className="message-trailing">{trailing}</div>}
      <MessagePrimitive.Error>
        <span role="status">La respuesta no pudo completarse.</span>
      </MessagePrimitive.Error>
    </MessagePrimitive.Root>
  );
});

// Firma de cada respuesta; mientras responde, el ícono lleva un anillo que late (ver el tema).
function MessageAuthor({ name, logo }: { name?: string; logo?: string }) {
  return (
    <strong className="message-author">
      {logo && <span className="message-author-logo"><img src={logo} alt="" /></span>}
      {name || "Asistente"}
    </strong>
  );
}

function UserMessage() {
  const author = useAuiState((s) => s.message.metadata?.custom?.author) as string | undefined;
  const own = useAuiState((s) => s.message.metadata?.custom?.own);
  return (
    <MessagePrimitive.Root
      className={`message user${own ? " own" : ""}`}
      data-slot="aui_user-message-root"
    >
      <MessageAuthor name={author ?? "Vos"} />
      <MessagePrimitive.Attachments>
        {() => (
          <AttachmentPrimitive.Root className="attachment">
            <AttachmentPrimitive.Name />
          </AttachmentPrimitive.Root>
        )}
      </MessagePrimitive.Attachments>
      <MessagePrimitive.Parts />
    </MessagePrimitive.Root>
  );
}

function Composer({
  attachments,
  addAttachment,
  inputPlaceholder,
  composerBlocked,
}: Pick<ThreadProps, "attachments" | "addAttachment" | "inputPlaceholder" | "composerBlocked">) {
  return (
    <ComposerPrimitive.Root className="composer">
      {attachments}
      {/* El panel gestiona el foco inicial; autoFocus lo quitaría del menú al habilitar el editor. */}
      <ComposerPrimitive.Input
        addAttachmentOnPaste={false}
        placeholder={inputPlaceholder}
        rows={1}
        disabled={composerBlocked}
        enterKeyHint="send"
        aria-label="Mensaje al asistente"
      />
      <div className="composer-actions">
        {addAttachment}
        <AuiIf condition={(s) => !s.composer.canCancel}>
          <VoiceButton disabled={composerBlocked} />
        </AuiIf>
        <AuiIf condition={(s) => !s.composer.canCancel}>
          <ComposerPrimitive.Send className="send-button" aria-label="Enviar">
            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </ComposerPrimitive.Send>
        </AuiIf>
        <AuiIf condition={(s) => s.composer.canCancel}>
          <ComposerPrimitive.Cancel className="btn btn-outline-primary cancel-button" aria-label="Detener respuesta">Detener</ComposerPrimitive.Cancel>
        </AuiIf>
      </div>
    </ComposerPrimitive.Root>
  );
}
