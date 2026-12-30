import type { CitizenContact } from '../lib/types'

export default function CitizenContactDetails({ contact }: { contact: CitizenContact }) {
  if (contact.state === 'WITHHELD') return <span>Anonymous or protected · contact hidden</span>
  if (contact.state !== 'AVAILABLE' || !contact.full_name || !contact.mobile_number) {
    return <span>No contact details on this complaint</span>
  }

  return <span>
    {contact.full_name}{' · '}
    <a className="underline" href={`tel:${contact.mobile_number}`}>{contact.mobile_number}</a>
  </span>
}
