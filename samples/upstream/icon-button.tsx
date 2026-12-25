// Synthetic sample written for this prototype. Not copied from shadcn/ui.
// It only mimics the copy-paste component model: a project owns this file.
export function IconButton({ onDelete }: { onDelete: () => void }) {
  return (
    <button
      type="button"
      onClick={onDelete}
      className={[
        "inline-flex items-center justify-center rounded-md",
        "bg-zinc-900 text-white",
        "px-3 py-1.5",
        "outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
      ].join(" ")}
    >
      <TrashIcon />
    </button>
  );
}
