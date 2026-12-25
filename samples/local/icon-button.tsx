// Synthetic sample written for this prototype. Not copied from shadcn/ui.
// It only mimics the copy-paste component model: a project owns this file.
export function IconButton({ onDelete }: { onDelete: () => void }) {
  return (
    <button
      type="button"
      onClick={onDelete}
      className={[
        "inline-flex items-center justify-center rounded-md",
        "bg-emerald-700 text-white",
        "px-5 py-2",
        "outline-none",
      ].join(" ")}
    >
      <TrashIcon />
    </button>
  );
}
