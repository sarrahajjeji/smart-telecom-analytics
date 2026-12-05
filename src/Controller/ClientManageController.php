<?php

namespace App\Controller;

use App\Entity\Client;
use Doctrine\DBAL\Connection;
use Doctrine\ORM\EntityManagerInterface;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class ClientManageController extends AbstractController
{
    #[Route('/admin/clients/{id}', name: 'app_admin_client_show', requirements: ['id' => '\d+'])]
    public function show(Client $client, Connection $connection): Response
    {
        $consommations = $connection->fetchAllAssociative(
            'SELECT mois, data_mo, minutes_appel, sms_count, montant_facture, facture_payee
             FROM consommation WHERE client_id = ? ORDER BY mois DESC',
            [$client->getId()]
        );

        $risqueChurn = $connection->fetchAssociative(
            'SELECT probabilite_churn, niveau_risque FROM resultats_ml WHERE client_id = ?',
            [$client->getId()]
        );

        $segment = $connection->fetchOne(
            'SELECT segment FROM segments_ml WHERE client_id = ?',
            [$client->getId()]
        );

        return $this->render('admin_dashboard/client_show.html.twig', [
            'client' => $client,
            'consommations' => $consommations,
            'risqueChurn' => $risqueChurn,
            'segment' => $segment ?: null,
        ]);
    }

    #[Route('/admin/clients/{id}/edit', name: 'app_admin_client_edit', requirements: ['id' => '\d+'])]
    public function edit(Client $client, Request $request, EntityManagerInterface $em): Response
    {
        if ($request->isMethod('POST')) {
            $client->setNom($request->request->get('nom'));
            $client->setPrenom($request->request->get('prenom'));
            $client->setTelephone($request->request->get('telephone'));
            $client->setGouvernorat($request->request->get('gouvernorat'));
            $client->setTypeAbonnement($request->request->get('typeAbonnement'));

            $em->flush();

            $this->addFlash('success', 'Client mis à jour avec succès.');

            return $this->redirectToRoute('app_admin_client_show', ['id' => $client->getId()]);
        }

        return $this->render('admin_dashboard/client_edit.html.twig', [
            'client' => $client,
        ]);
    }

    #[Route('/admin/clients/{id}/delete', name: 'app_admin_client_delete', methods: ['POST'], requirements: ['id' => '\d+'])]
    public function delete(Client $client, Request $request, EntityManagerInterface $em, Connection $connection): Response
    {
        if ($this->isCsrfTokenValid('delete-client-' . $client->getId(), $request->request->get('_token'))) {
            $clientId = $client->getId();
            $userId = $client->getUser()->getId();

            // On supprime d'abord tout ce qui référence le client / l'utilisateur,
            // sinon MySQL refuse le DELETE (contraintes de clé étrangère).
            $connection->executeStatement('DELETE FROM consommation WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM resultats_ml WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM segments_ml WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM reset_password_request WHERE user_id = ?', [$userId]);

            $em->remove($client->getUser());
            $em->flush();

            $this->addFlash('success', 'Client supprimé avec succès.');
        }

        return $this->redirectToRoute('app_admin_clients');
    }
}