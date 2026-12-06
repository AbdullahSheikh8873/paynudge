/** An unknown or mistyped invoice link. No link into the app: the client has no account. */
export default function InvoiceNotFound() {
  return (
    <>
      <h1>Invoice not found</h1>
      <p>This invoice link is not valid. Check that the whole link from the email was copied.</p>
    </>
  );
}
